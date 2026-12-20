#!/usr/bin/env python3
"""Check work records and report explicit review requests pinned to Git commits."""

from __future__ import annotations

import argparse
import collections
import datetime as dt
import json
import os
import re
import subprocess
import sys
from pathlib import Path

STATUS = ("done", "in_review", "in_progress", "blocked", "todo")
FOLDER = "docs/progress"
CATALOG = "docs/tasks"
CONFIG = "reviews.json"
LEGACY_CONFIG = "board.json"
SCENES = "story_scenes.json"


def text(value):
    return isinstance(value, str) and bool(value.strip())


def require(ok, message):
    if not ok:
        raise ValueError(message)


def parse(blob, name):
    try:
        obj = json.loads(blob.decode("utf-8-sig"))
    except (ValueError, UnicodeError) as exc:
        raise ValueError(f"{name} 读取失败，{exc}") from exc
    require(isinstance(obj, dict), f"{name} 顶层须为 JSON 对象")
    return obj


def fields(obj, keys, where):
    for key in keys:
        require(text(obj.get(key)), f"{where} 缺少非空文本 {key}")


def validate(data, name, is_scene=False):
    key = "scenes" if is_scene else "tasks"
    if not is_scene:
        fields(data, ["id", "name", "branch"], name)
        if "updated_at" in data:
            try:
                if (
                    dt.date.fromisoformat(data["updated_at"]).isoformat()
                    != data["updated_at"]
                ):
                    raise ValueError
            except (ValueError, TypeError) as exc:
                raise ValueError(f"{name} updated_at 须为有效日期 YYYY-MM-DD") from exc
        for k in ("next_focus", "role", "exclusive_dir"):
            require(isinstance(data.get(k, ""), str), f"{name} {k} 须为文本")
    items = data.get(key)
    require(isinstance(items, list), f"{name} 缺少数组 {key}")
    seen = set()
    for n, item in enumerate(items, 1):
        loc = f"{name} {key} 第 {n} 项"
        require(isinstance(item, dict), f"{loc} 须为对象")
        fields(item, ["id"], loc)
        loc = f"{name} {item['id']}"
        require(item["id"] not in seen, f"{loc} 编号重复")
        seen.add(item["id"])
        fields(item, ["name", "act", "owners"] if is_scene else ["title"], loc)
        status = item.get("status")
        require(text(status) and status in STATUS, f"{loc} 非法状态 status={status!r}")
        for k in ("note", "evidence", "blocked_by", "milestone", "priority"):
            require(isinstance(item.get(k, ""), str), f"{loc} {k} 须为文本")

        # Legacy scene sheets store acceptance or dependency details in note.
        for state, field in (("done", "evidence"), ("blocked", "blocked_by")):
            if status == state and not text(item.get(field)):
                require(
                    is_scene and text(item.get("note")), f"{loc} {status} 必填 {field}"
                )
    return items


def combine_report(report, name, catalog):
    """Join a lead-owned catalog to sparse progress, without writing either file.

    Older commits and projects without a catalog still use a complete profile.
    Archive membership changes only in the catalog, so the underlying evidence
    does not need to move between files when a task is retired or restored.
    """
    if catalog is None:
        validate(report, name)
        return report
    location = f"{CATALOG}/{name}"
    fields(catalog, ["id", "name", "branch"], location)
    require(catalog["id"] == report.get("id"), f"{name} 与任务表成员不匹配")
    require(not (set(report) - {"id", "updated_at", "tasks", "playtests"}),
            f"{name} 仅写进度，分工和任务定义由负责人维护")
    require(not ({"updated_at", "playtests"} & catalog.keys()), f"{location} 不能写成员进度")
    require(isinstance(report.get("tasks"), list), f"{name} 缺少数组 tasks")
    require(isinstance(report.get("playtests", []), list), f"{name} playtests 应为数组")
    progress = {}
    for item in report["tasks"]:
        require(isinstance(item, dict), f"{name} 进度须为对象")
        fields(item, ["id", "status"], name)
        code = item["id"]
        require(code not in progress, f"{name} {code} 编号重复")
        require(not (set(item) - {"id", "status", "evidence", "blocked_by"}),
                f"{name} {code} 只能写状态、证据与阻塞原因")
        if item["status"] == "in_review":
            fields(item, ["evidence"], code)
        progress[code] = item
    merged = {**catalog, **report}
    seen = set()
    for group in ("tasks", "archived_tasks"):
        if group == "archived_tasks" and group not in catalog:
            continue
        definitions = catalog.get(group)
        require(isinstance(definitions, list), f"{location} 缺少数组 {group}")
        merged[group] = []
        for item in definitions:
            require(isinstance(item, dict), f"{location} 任务须为对象")
            fields(item, ["id", "title"], location)
            code = item["id"]
            require(code not in seen, f"{location} {code} 编号重复")
            seen.add(code)
            require(not (set(item) - {"id", "title", "milestone", "priority", "note"}),
                    f"{location} {code} 定义不能包含进度字段")
            merged[group].append({**item, **progress.pop(code, {"status": "todo"})})
        validate({**merged, "tasks": merged[group]}, name)
    require(not progress, f"{name} 未分配的任务 " + ", ".join(sorted(progress)))
    return merged


def report_at(root, name, sha, *, optional=False):
    """Both halves must come from this exact revision, including old receipts."""
    raw = git(root, "show", f"{sha}:{FOLDER}/{name}")
    if optional and raw is None:
        return None
    require(raw is not None, f"缺少 {name}")
    catalog = git(root, "show", f"{sha}:{CATALOG}/{name}")
    return combine_report(parse(raw, name), name,
                          parse(catalog, name) if catalog is not None else None)


def git(root, *args):
    """A failed query is unknown, never evidence for a zero count."""
    try:
        res = subprocess.run(
            ["git", "-C", str(root), *args],
            capture_output=True,
            timeout=12,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    return res.stdout if res.returncode == 0 else None


def query(root, *args):
    b = git(root, *args)
    return b.decode("utf-8", "replace").strip() if b is not None else ""


def resolve(root, branch, remote):
    # Resolve only branch heads, then use immutable object IDs for the entire read.
    for ref, label in [
        (f"refs/remotes/{remote}/{branch}", f"{remote}/{branch}"),
        (f"refs/heads/{branch}", branch),
    ]:
        sha = query(
            root, "rev-parse", "--verify", "--end-of-options", ref + "^{commit}"
        )
        if sha:
            return label, sha
    return branch, ""


def review_policy(config):
    """Optional review rules. Never modifies progress records or acceptance counts."""
    if "review_queue" not in config:
        return None
    policy = config["review_queue"]
    require(isinstance(policy, dict), "reviews.json review_queue 应为对象")
    guard = policy.get("check_submissions", False)
    require(type(guard) is bool, "reviews.json check_submissions 必须是布尔值")
    returned, approved = {}, {}
    for kind in ("returned", "approved"):
        items = policy.get(kind, [])
        require(isinstance(items, list), f"reviews.json review_queue.{kind} 应为数组")
        for item in items:
            require(isinstance(item, dict), f"reviews.json {kind} 须为对象")
            fields(item, ["member", "head"], f"reviews.json {kind}")
            require(re.fullmatch(r"[0-9a-f]{40}(?:[0-9a-f]{24})?", item["head"]),
                    "reviews.json 请使用完整 Git 提交号")
            if kind == "approved":
                fields(item, ["task", "verification"], "reviews.json approved")
                approved[item["member"], item["task"], item["head"]] = item["verification"]
                continue
            codes = item.get("tasks")
            require(isinstance(codes, list) and codes and all(text(c) for c in codes),
                    "reviews.json 退回记录必须指定任务编号")
            for code in codes:
                returned[item["member"], code] = item["head"]
    return returned, approved, guard


def check_submission(root, branch, target, sha, base):
    """Check immutable Git objects using this skill's guard, never the submitted scripts."""
    command = [sys.executable, "-I", "-B", "-X", "utf8",
               str(Path(__file__).resolve().with_name("team_guard.py")),
               "check", "--branch", branch, "--target", target, "--base", base, "--head", sha]
    try:
        result = subprocess.run(command, cwd=root, capture_output=True, encoding="utf8",
                                errors="replace", timeout=60, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ValueError(f"提交检查未完成，{exc}") from exc
    require(result.returncode == 0, result.stderr.strip() or "提交检查未通过")


def request_at(root, filename, member, sha, code):
    report = report_at(root, filename, sha)
    tasks = report["tasks"]
    require(report["id"] == member["id"] and report["branch"] == member["branch"],
            f"{filename} 成员或分支字段不符")
    task = next((r for r in tasks if r["id"] == code), None)
    require(task is not None and task["status"] == "in_review" and text(task.get("evidence")),
            "提验需要本人任务、in_review 和复验说明 evidence")
    return task


def requested_reviews(root, filename, member, head, base, policy, data):
    """Use a single explicit request per task, pinned to its submitted revision."""
    returned, approved, guard = policy
    mid = member["id"]
    log = git(root, "log", "--first-parent", "--no-merges", "--format=%H %s",
              "--grep=^提验", f"{base}..{head}")
    require(log is not None, f"{filename} 无法读取提验记录")
    seen = set()
    for line in log.decode("utf8", "replace").splitlines():
        sha, _, subject = line.partition(" ")
        match = re.fullmatch(r"提验\s+(\S+)", subject)
        if not match or match[1] in seen:
            continue
        code = match[1]
        seen.add(code)
        stop = returned.get((mid, code))
        try:
            if stop:
                if sha == stop:
                    continue
                # A rewritten history must not silently re-open a rejected task.
                common = query(root, "merge-base", stop, sha)
                require(common in (sha, stop), "退回版本与提验历史不连贯，请核对")
                if common == sha:
                    continue
            task = request_at(root, filename, member, sha, code)
            if guard:
                check_submission(root, member["branch"], data["base"], sha, base)
        except ValueError as exc:
            data["review_issues"].append(f"{mid} {code} {sha[:7]}　{exc}")
            continue
        entry = {
            "id": code, "title": task["title"], "kind": "重新提验" if stop else "提验",
            "detail": task["evidence"], "owner": member["name"], "member": mid,
            "branch": member["branch"], "priority": task.get("priority", "—"),
            "hash": sha[:7], "commit": sha,
        }
        verification = approved.get((mid, code, sha))
        if verification:
            data["approved"].append(dict(entry, kind="通过待合入", detail=verification))
        else:
            data["changes"].append(entry)


def integrated_approvals(root, name, member, base, policy):
    """Only promote the exact approved, integrated task, leaving every profile untouched."""
    returned, approved, _ = policy
    tasks = {t["id"]: t for t in member["tasks"] if t["status"] == "in_review"}
    for (mid, code, sha), verification in approved.items():
        if mid != member["id"] or code not in tasks or not base:
            continue
        if query(root, "merge-base", sha, base) != sha:
            continue
        stop = returned.get((mid, code))
        if stop and (stop == sha or query(root, "merge-base", stop, sha) != stop):
            continue
        if query(root, "log", "-1", "--format=%s", sha) != f"提验 {code}":
            continue
        record = request_at(root, name, member, sha, code)
        # 已按原提交验过的进度不随排期调整失效。进度或证据有改动仍需重验。
        if all(tasks[code].get(k) == record.get(k)
               for k in (tasks[code].keys() | record.keys()) - {"milestone", "priority"}):
            tasks[code].update(status="done", evidence=f"{sha[:7]} · {verification}")


def resolved_dependencies(root, name, member, base, records):
    """A fix only supersedes the matching historical report on a descendant baseline."""
    notes = {}
    blocked = {t["id"]: t for t in member["tasks"] if t["status"] == "blocked"}
    for row in records:
        require(isinstance(row, dict), "resolved_blockers 须为对象数组")
        fields(row, ["member", "task", "head", "next_step"], "resolved_blockers")
        sha, code = row["head"], row["task"]
        require(re.fullmatch(r"[0-9a-f]{40}(?:[0-9a-f]{24})?", sha), "解阻记录请使用完整提交号")
        if row["member"] != member["id"] or code not in blocked:
            continue
        if query(root, "merge-base", sha, base) != sha:
            continue
        original = report_at(root, name, sha, optional=True)
        # 负责人改了标题、周次或优先级，不能让同一条旧困难复活。
        if original is not None and any(
            all(t.get(k) == blocked[code].get(k) for k in ("id", "status", "blocked_by", "evidence"))
            for t in original["tasks"]
        ):
            notes[code] = sha[:7] + " · " + row["next_step"]
    return notes


def inspect_branch(root, name, member, data, base_sha, remote, shallow, policy=None):
    branch = member["branch"]
    is_base = branch == data["base"]
    ref, head = (
        (data["base_ref"], base_sha) if is_base else resolve(root, branch, remote)
    )
    info = {
        "ref": ref,
        "hash": head[:7] or "—",
        "date": "—",
        "subject": "",
        "behind": None,
        "unmerged": None,
        "note": "",
        "label": "未知",
    }
    member["_git"] = info
    if not head:
        info["note"] = "找不到分支或 Git 不可用"
        return
    log = query(root, "log", "-1", "--format=%as|%s", head)
    info["date"], _, info["subject"] = log.partition("|")
    if is_base:
        info.update(label="集成基线", unmerged=0, behind=0)
        return
    if not base_sha or shallow:
        info["note"] = "缺少集成基线或 Git 历史不完整"
        return
    counts = query(
        root, "rev-list", "--left-right", "--count", f"{base_sha}...{head}"
    ).split()
    if len(counts) != 2 or not all(n.isdigit() for n in counts):
        info["note"] = "无法统计提交差异"
        return
    behind, ahead = map(int, counts)
    badges = []
    if ahead:
        badges.append(f"分支独有 {ahead}" if policy is not None else f"待合入 {ahead}")
    if behind:
        badges.append(f"落后 {behind}")
    info.update(unmerged=ahead, behind=behind, label=" · ".join(badges) or "已同步")
    if ref == branch:
        info["note"] = "仅有本地分支"
    if ahead and ref != branch and policy is not None:
        requested_reviews(root, name, member, head, base_sha, policy, data)


def development_signals(root, data, remote, base_sha):
    """只读已同步分支的本人进度。不能用分支任务定义、审批或代码覆盖可信版本。"""
    signals = {}
    for member in data["members"]:
        info = member["_git"]
        if not info.get("unmerged") or not info["ref"].startswith(remote + "/"):
            continue
        sha = query(root, "rev-parse", "--verify", "refs/remotes/" + info["ref"])
        if not sha or query(root, "merge-base", base_sha, sha) != base_sha:
            continue
        name = member["id"] + ".json"
        raw = git(root, "show", f"{sha}:{FOLDER}/{name}")
        catalog = git(root, "show", f"{base_sha}:{CATALOG}/{name}")
        if raw is None or catalog is None:
            continue
        try:
            report = combine_report(parse(raw, name), name, parse(catalog, name))
        except ValueError:
            data["review_issues"].append(f"{name} 进度格式有误，已沿用集成记录")
            continue
        current = {t["id"]: t for t in member["tasks"]}
        for row in report["tasks"]:
            if row["status"] in ("in_progress", "blocked"):
                signals[row["id"]] = row
                if row != current[row["id"]]:
                    data.get("resolved_blockers", {}).pop(row["id"], None)
    return signals


def load_reviews(root, args):
    folder = root / FOLDER
    config = {}
    if not (args.integrated and args.base_ref):
        current = settings_file(p.name for p in folder.glob("*.json"))
        if current:
            config = parse((folder / current).read_bytes(), current)
    view_config = config
    base, remote = config.get("base", "develop"), config.get("remote", "origin")
    require(text(base) and text(remote), "reviews.json base 与 remote 须为非空文本")
    base_ref, base_sha = resolve(root, base, remote)
    if args.base_ref:
        base_ref = args.base_ref
        base_sha = query(
            root, "rev-parse", "--verify", "--end-of-options", base_ref + "^{commit}"
        )
        require(base_sha, f"无法读取基线 {base_ref}")
    if args.integrated:
        require(base_sha, f"无法读取集成分支 {base}")
        files = query(
            root,
            "-c",
            "core.quotepath=false",
            "ls-tree",
            "--name-only",
            base_sha,
            f"{FOLDER}/",
        )
        names = sorted(Path(p).name for p in files.splitlines() if p.endswith(".json"))
        # Never apply an uncommitted roster to an integrated snapshot.
        config = {}
        name = settings_file(names)
        if name:
            raw = git(root, "show", f"{base_sha}:{FOLDER}/{name}")
            require(raw is not None, f"基线无法读取 {name}")
            config = parse(raw, name)
        base, remote = config.get("base", base), config.get("remote", remote)
    else:
        names = sorted(p.name for p in folder.glob("*.json"))
    # On the lead's current branch, local display preferences can hide returned submissions
    # before publication. Never borrow the worktree roster/status or alter historical queries.
    local_view = (args.integrated and not args.base_ref and "review_queue" in view_config
                  and query(root, "branch", "--show-current") == base)
    selected = view_config if local_view else config
    policy = review_policy(selected)
    resolutions = selected.get("review_queue", {}).get("resolved_blockers", [])
    require(isinstance(resolutions, list), "resolved_blockers 应为数组")
    release = config.get("release", "main")
    title = config.get("title", root.name)
    scene_priority = config.get("scene_priority", "—")
    require(
        all(text(k) for k in (base, remote, release, title, scene_priority)),
        "reviews.json 项目名、分支名与场次优先级须为非空文本",
    )
    expected = config.get("scene_count")
    require(
        expected is None or (type(expected) is int and expected >= 0),
        "reviews.json scene_count 须为非负整数",
    )
    release_ref, release_sha = resolve(root, release, remote)
    detected = [n for n in names if n not in (CONFIG, LEGACY_CONFIG, SCENES)]
    roster = config.get("members", detected)
    require(isinstance(roster, list) and roster, f"{FOLDER} 未发现成员档案")
    require(
        all(text(n) and Path(n).name == n and n.endswith(".json") for n in roster),
        "reviews.json members 须为 JSON 文件名数组",
    )
    require(len(set(roster)) == len(roster), "reviews.json members 成员档案重复")
    missing = sorted(set(roster) - set(detected))
    require(not missing, "缺少成员档案 " + ", ".join(missing))
    extra = sorted(set(detected) - set(roster))
    require(not extra, "请在 reviews.json 登记新成员 " + ", ".join(extra))
    require(SCENES in names or not config.get("scene_count"), f"缺少 {SCENES}")

    def read(name):
        if args.integrated:
            blob = git(root, "show", f"{base_sha}:{FOLDER}/{name}")
            require(blob is not None, f"基线无法读取 {name}")
            return parse(blob, name)
        local = (folder / name).read_bytes()
        return parse(local, name)

    data = {
        "title": title,
        "base": base,
        "base_ref": base_ref,
        "base_hash": base_sha[:7] or "—",
        "release_ref": release_ref,
        "release_hash": release_sha[:7] or "—",
        "generated_at": dt.datetime.now().astimezone().strftime("%Y-%m-%d %H:%M %z"),
        "members": [],
        "scenes": [],
        "blockers": [],
        "changes": [],
    }
    if policy is not None:
        data.update(explicit_reviews=True, review_issues=[], approved=[], resolved_blockers={},
                    local_review_filter=local_view and view_config["review_queue"] != config.get("review_queue"))
    ids = {}
    shallow = query(root, "rev-parse", "--is-shallow-repository") == "true"
    for name in roster:
        if args.integrated:
            m = report_at(root, name, base_sha)
        else:
            catalog = root / CATALOG / name
            m = combine_report(read(name), name, parse(catalog.read_bytes(), name) if catalog.is_file() else None)
        tasks = m["tasks"]
        for code in [m["id"], *(t["id"] for t in tasks)]:
            require(code not in ids, f"{name} 编号 {code} 与 {ids.get(code)} 重复")
            ids[code] = name
        if policy is not None and not shallow and args.integrated:
            # Local filters may defer a review, but only committed approvals count as done.
            confirmed = review_policy(config)
            if confirmed is not None:
                integrated_approvals(root, name, m, base_sha, confirmed)
            notes = resolved_dependencies(root, name, m, base_sha, resolutions)
            if notes:
                data["resolved_blockers"].update(notes)
                m["_focus"] = " ".join(notes.values())
        inspect_branch(root, name, m, data, base_sha, remote, shallow, policy)
        data["members"].append(m)
        for t in tasks:
            if t["status"] == "blocked" and t["id"] not in data.get("resolved_blockers", {}):
                data["blockers"].append(
                    {
                        "id": t["id"],
                        "owner": m["name"],
                        "title": t["title"],
                        "priority": t.get("priority", "—"),
                        "why": t["blocked_by"],
                        "kind": "task",
                    }
                )
    if SCENES in names:
        sheet = read(SCENES)
        data["scenes"] = validate(sheet, SCENES, True)
        require(
            expected is None or expected == len(data["scenes"]),
            f"{SCENES} 应包含 {expected} 场",
        )
        for s in data["scenes"]:
            s.setdefault("priority", scene_priority)
            require(
                s["id"] not in ids,
                f"{SCENES} 编号 {s['id']} 与 {ids.get(s['id'])} 重复",
            )
            if s["status"] == "blocked":
                data["blockers"].append(
                    {
                        "id": s["id"],
                        "owner": s["owners"],
                        "title": s["name"],
                        "priority": s["priority"],
                        "why": s.get("blocked_by") or s["note"],
                        "kind": "scene",
                    }
                )
    data["blockers"].sort(key=lambda b: (b["priority"], b["id"]))
    data["source"] = (
        f"集成快照 · {base_ref}" if args.integrated else "工作区预览 · 未确认集成"
    )
    if policy is not None:
        returned, approved, _ = policy
        known = {m["id"] for m in data["members"]}
        require(all(key[0] in known for key in (*returned, *approved)), "reviews.json 提验记录含未登记成员")
        # Keep baseline totals intact. Exclude returned items only from the actionable inbox.
        active = {(r["member"], r["id"]) for r in data["changes"] + data["approved"]}
        data["returned_tasks"] = [
            t["id"] for m in data["members"] for t in m["tasks"]
            if t["status"] == "in_review" and (m["id"], t["id"]) in returned
            and (m["id"], t["id"]) not in active
        ]
    data["tasks"] = counts([t for m in data["members"] for t in m["tasks"]])
    data["acceptance"] = counts(data["scenes"])
    if config.get("delivery_plan"):
        from team_plan import PLAN, brief, validate_plan
        require(config["delivery_plan"] == PLAN, "排期文件路径有误")
        raw = git(root, "show", f"{base_sha}:{PLAN}") if args.integrated else (root / PLAN).read_bytes()
        require(raw is not None, f"缺少 {PLAN}")
        plan = parse(raw, PLAN)
        if any(getattr(args, key, None) for key in ("brief", "member", "alerts")):
            if not args.integrated and policy and not shallow and base_sha:
                for name, member in zip(roster, data["members"]):
                    data["resolved_blockers"].update(resolved_dependencies(root, name, member, base_sha, resolutions))
            signals = (development_signals(root, data, remote, base_sha)
                       if args.integrated and not args.base_ref else {})
            data["brief"] = brief(plan, data, signals)
        else:
            validate_plan(plan, data["members"], data["scenes"])
    return data


def counts(items):
    c = collections.Counter(t["status"] for t in items)
    return {k: c[k] for k in STATUS} | {
        "total": len(items),
        "pct": round(100 * c["done"] / len(items), 1) if items else 0.0,
    }


def settings_file(files):
    """Allow reading previous versions, never combine two sources of decisions."""
    files = set(files)
    found = [name for name in (CONFIG, LEGACY_CONFIG) if name in files]
    require(len(found) <= 1, f"请合并旧配置，只保留 {CONFIG}")
    return found[0] if found else None


def local_cache(root):
    # Linked worktrees and different assistant clients share the same local receipts.
    common = query(root, "rev-parse", "--git-common-dir")
    require(common, "无法确定 Git 本机目录")
    return (root / common).resolve() / "team-progress-cn" / "notifications"


def receipt(folder, item):
    # One non-merge Git commit can explicitly request just one task.
    sha = item["commit"]
    require(re.fullmatch(r"[0-9a-f]{40}(?:[0-9a-f]{24})?", sha), "无效提验提交号")
    return folder / sha


def day_lock(folder):
    """Share a short-lived OS lock across clients. A crash releases it automatically."""
    folder.mkdir(parents=True, exist_ok=True)
    handle = (folder / "check.lock").open("a+b")
    try:
        if os.name == "nt":
            import msvcrt
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError as exc:
        handle.close()
        if isinstance(exc, (BlockingIOError, PermissionError)):
            return None
        raise
    return handle


def first_today(root, folder, today):
    """Refresh remote refs once on a work day. Never run code from member branches."""
    mark = folder / "last-check"
    if mark.is_file() and mark.read_text("ascii").strip() == today:
        return False
    config = settings_file(p.name for p in (root / FOLDER).glob("*.json"))
    require(config, f"请先在 {FOLDER}/{CONFIG} 登记团队与提验规则")
    settings = parse((root / FOLDER / config).read_bytes(), config)
    remote = settings.get("remote", "origin")
    base = settings.get("base", "develop")
    require(query(root, "branch", "--show-current") == base, f"请在可信的 {base} 执行开工检查")
    require(text(remote) and remote in query(root, "remote").splitlines(), "请检查远端配置")
    result = subprocess.run(["git", "-C", str(root), "fetch", "--prune", "--", remote],
                            capture_output=True, timeout=120, check=False,
                            env=dict(os.environ, GIT_TERMINAL_PROMPT="0"))
    require(result.returncode == 0, "同步远端失败，未记录今日检查，请检查网络和仓库权限")
    require(resolve(root, base, remote)[0] != base, "缺少远端集成基线")
    return True


def main():
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path.cwd(), help="项目根目录")
    cli.add_argument("--base-ref", help="指定基线，例如 develop、origin/develop 或提交号")
    cli.add_argument("--integrated", action="store_true", help="读取集成基线的档案")
    cli.add_argument("--json", action="store_true", help="输出机器可读结果")
    group = cli.add_mutually_exclusive_group()
    group.add_argument("--check", action="store_true", help="只校验档案和提验")
    group.add_argument("--brief", action="store_true", help="查看可玩阶段和每人一项重点")
    group.add_argument("--member", help="查看本人当前任务和按周安排，例如 member2")
    group.add_argument("--alerts", action="store_true", help="负责人开工时仅看新增困难和延期，不联网")
    group.add_argument("--new", action="store_true", help="只列尚未告知的有效提验，不联网")
    group.add_argument("--start-day", action="store_true", help="负责人每天首次开工时刷新并查新")
    group.add_argument("--ack", nargs="+", metavar="SHA", help="只记录已告知的完整提交号，不代表通过")
    args = cli.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    root = args.root.resolve()
    notifications = args.new or args.start_day or args.ack
    today = dt.date.today().isoformat()
    lock = None
    try:
        if args.alerts:
            require(not args.base_ref, "历史基线不能产生提醒")
            args.integrated = True
        if notifications:
            require(not args.base_ref, "历史基线只供查阅，不能生成或确认提醒")
            args.integrated = True
            folder = local_cache(root)
            if args.start_day:
                lock = day_lock(folder)
            if args.start_day and (lock is None or not first_today(root, folder, today)):
                if args.json:
                    print("[]")
                return 0
        data = load_reviews(root, args)
        if args.brief or args.member or args.alerts:
            from team_plan import display
            require("brief" in data, "该版本没有启用按周计划")
            report = data["brief"]
            if args.alerts:
                require(query(root, "branch", "--show-current") == data["base"]
                        and data["base_ref"] != data["base"], "请在可信集成分支同步远端后检查困难")
                cache = local_cache(root) / "risks.json"
                old = parse(cache.read_bytes(), cache.name) if cache.is_file() else {}
                new = [r for r in report["risks"] if r not in old.get("risks", [])]
                print(json.dumps(new, ensure_ascii=False) if args.json else "\n".join(new))
                sys.stdout.flush()
                cache.parent.mkdir(parents=True, exist_ok=True)
                temp = cache.with_suffix(f".{os.getpid()}.tmp")
                temp.write_text(json.dumps({"risks": report["risks"]}, ensure_ascii=False), encoding="utf8")
                temp.replace(cache)
                return 0
            if args.member:
                report["people"] = [p for p in report["people"] if p["id"] == args.member]
                require(report["people"], "成员编号不存在")
            if args.json:
                print(json.dumps(report["people"][0] if args.member else report, ensure_ascii=False))
            else:
                display(report, args.member)
            return 0
        if args.check:
            print(f"档案有效，{len(data['members'])} 人，{len(data['scenes'])} 场")
            for issue in data.get("review_issues", []):
                print(f"提验未入队　{issue}", file=sys.stderr)
            return 0
        pending = data["changes"] if data.get("explicit_reviews") else []
        if notifications:
            require(data.get("explicit_reviews"), f"请先在 {CONFIG} 配置 review_queue")
            require(query(root, "rev-parse", "--is-shallow-repository") == "false",
                    "Git 历史不完整，无法可靠查新")
            if args.ack:
                by_sha = {r["commit"]: r for r in pending}
                require(all(sha in by_sha for sha in args.ack), "只可记录仍待验的完整提交号")
                folder.mkdir(parents=True, exist_ok=True)
                for sha in args.ack:
                    item = by_sha[sha]
                    receipt(folder, item).write_text(today, encoding="ascii")
                return 0
            pending = [r for r in pending if not receipt(folder, r).exists()]
        if args.json:
            print(json.dumps(pending if notifications else data, ensure_ascii=False, allow_nan=False))
        else:
            for r in pending:
                print(f"{r['owner']} · {r['kind']} {r['id']} · {r['title']} · {r['commit']}")
                print(r["detail"])
        if args.start_day:
            sys.stdout.flush()
            # Today's remote check and the individual delivery receipts are independent.
            folder.mkdir(parents=True, exist_ok=True)
            (folder / "last-check").write_text(today, encoding="ascii")
        return 0
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        print(f"提验检查未完成　{exc}", file=sys.stderr)
        return 1
    finally:
        if lock is not None:
            lock.close()


if __name__ == "__main__":
    sys.exit(main())
