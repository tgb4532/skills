#!/usr/bin/env python3
"""Validate per-member progress, compare Git refs and generate the offline board."""

from __future__ import annotations

import argparse
import collections
import datetime as dt
import html
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

STATUS = {
    "done": ("已验收", "✅", "#15803d", "#dcfce7"),
    "in_review": ("待复验", "🔍", "#2563eb", "#dbeafe"),
    "in_progress": ("开发中", "🔨", "#b45309", "#fef3c7"),
    "blocked": ("阻塞中", "🚧", "#be123c", "#ffe4e6"),
    "todo": ("未开始", "⬜", "#475569", "#f1f5f9"),
}
META = {
    k: dict(zip(("label", "icon", "color", "bg"), v, strict=True))
    for k, v in STATUS.items()
}
FOLDER = "docs/progress"
CONFIG = "board.json"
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


def report_changes(root, filename, member, head, base):
    """Compare only the owner's file from the common ancestor, never the whole branch."""
    ancestor = query(root, "merge-base", head, base)
    require(ancestor, "无共同提交，未比较自报")
    path = f"{FOLDER}/{filename}"
    before = git(root, "show", f"{ancestor}:{path}")
    after = git(root, "show", f"{head}:{path}")
    if before is None and after is None:
        require(
            not query(root, "ls-tree", "--name-only", head, path),
            f"{filename} 读取失败",
        )
        return []
    if before == after:
        return []
    require(after is not None, f"{filename} 在分支中已移除或读取失败")
    original = parse(before, filename) if before is not None else {"tasks": []}
    recent = parse(after, filename)
    validate(recent, filename)
    require(
        recent["id"] == member["id"] and recent["branch"] == member["branch"],
        f"{filename} 成员或分支字段不符",
    )
    if before is not None:
        validate(original, filename)
    old = {item["id"]: item for item in original["tasks"]}
    new = {item["id"]: item for item in recent["tasks"]}
    current = {item["id"]: item for item in member["tasks"]}
    changes = []
    # The branch may have moved on since the owner last edited this report.
    report_sha = query(root, "log", "-1", "--format=%H", head, "--", path)

    def add(code, title, kind, detail):
        changes.append(
            {
                "id": code,
                "title": title,
                "kind": kind,
                "detail": detail,
                "owner": member["name"],
                "branch": member["branch"],
                "hash": report_sha[:7] or "—",
            }
        )

    for code in dict.fromkeys([*new, *old]):
        was, now = old.get(code), new.get(code)
        if was == now or current.get(code) == now:
            continue
        if now is None:
            add(code, was["title"], "移除", "分支已移除，基线记录仍保留")
            continue
        desc = "自报完成" if now["status"] == "done" else STATUS[now["status"]][0]
        if was and was["status"] != now["status"]:
            desc = STATUS[was["status"]][0] + " → " + desc
        detail = " · ".join(
            filter(None, (desc, now.get("blocked_by"), now.get("evidence")))
        )
        add(code, now["title"], "更新" if was else "新增", detail)
    focus = recent.get("next_focus")
    if focus and focus not in (original.get("next_focus"), member.get("next_focus")):
        add(recent["id"], "下一步", "下一步", focus)
    return changes


def review_policy(config):
    """Optional display policy. Never modifies progress records or acceptance counts."""
    if "review_queue" not in config:
        return None
    policy = config["review_queue"]
    require(isinstance(policy, dict), "board.json review_queue 应为对象")
    guard = policy.get("check_submissions", False)
    require(type(guard) is bool, "board.json check_submissions 必须是布尔值")
    returned, approved = {}, {}
    for kind in ("returned", "approved"):
        items = policy.get(kind, [])
        require(isinstance(items, list), f"board.json review_queue.{kind} 应为数组")
        for item in items:
            require(isinstance(item, dict), f"board.json {kind} 须为对象")
            fields(item, ["member", "head"], f"board.json {kind}")
            require(re.fullmatch(r"[0-9a-f]{40}(?:[0-9a-f]{24})?", item["head"]),
                    "board.json 请使用完整 Git 提交号")
            if kind == "approved":
                fields(item, ["task", "verification"], "board.json approved")
                approved[item["member"], item["task"], item["head"]] = item["verification"]
                continue
            codes = item.get("tasks")
            require(isinstance(codes, list) and codes and all(text(c) for c in codes),
                    "board.json 退回记录必须指定任务编号")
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
    blob = git(root, "show", f"{sha}:{FOLDER}/{filename}")
    require(blob is not None, f"缺少 {filename}")
    report = parse(blob, filename)
    tasks = validate(report, filename)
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
        if tasks[code] == record:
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
        original = git(root, "show", f"{sha}:{FOLDER}/{name}")
        if original is not None and blocked[code] in parse(original, name).get("tasks", []):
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
    if ahead:
        try:
            if policy is None:
                data["changes"].extend(report_changes(root, name, member, head, base_sha))
            elif ref != branch:
                requested_reviews(root, name, member, head, base_sha, policy, data)
        except ValueError as exc:
            label = "自报" if policy is None else "提验"
            info["note"] = f"{label}未计入，{exc}"


def load_board(root, args):
    folder = root / FOLDER
    config = {}
    if (folder / CONFIG).is_file() and not (args.integrated and args.base_ref):
        config = parse((folder / CONFIG).read_bytes(), CONFIG)
    view_config = config
    base, remote = config.get("base", "develop"), config.get("remote", "origin")
    require(text(base) and text(remote), "board.json base 与 remote 须为非空文本")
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
        if CONFIG in names:
            raw = git(root, "show", f"{base_sha}:{FOLDER}/{CONFIG}")
            require(raw is not None, f"基线无法读取 {CONFIG}")
            config = parse(raw, CONFIG)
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
        "board.json 项目名、分支名与场次优先级须为非空文本",
    )
    expected = config.get("scene_count")
    require(
        expected is None or (type(expected) is int and expected >= 0),
        "board.json scene_count 须为非负整数",
    )
    release_ref, release_sha = resolve(root, release, remote)
    detected = [n for n in names if n not in (CONFIG, SCENES)]
    roster = config.get("members", detected)
    require(isinstance(roster, list) and roster, f"{FOLDER} 未发现成员档案")
    require(
        all(text(n) and Path(n).name == n and n.endswith(".json") for n in roster),
        "board.json members 须为 JSON 文件名数组",
    )
    require(len(set(roster)) == len(roster), "board.json members 成员档案重复")
    missing = sorted(set(roster) - set(detected))
    require(not missing, "缺少成员档案 " + ", ".join(missing))
    extra = sorted(set(detected) - set(roster))
    require(not extra, "请在 board.json 登记新成员 " + ", ".join(extra))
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
        "status_meta": META,
    }
    if policy is not None:
        data.update(explicit_reviews=True, review_issues=[], approved=[], resolved_blockers={},
                    local_review_filter=local_view and view_config["review_queue"] != config.get("review_queue"))
    ids = {}
    shallow = query(root, "rev-parse", "--is-shallow-repository") == "true"
    for name in roster:
        m = read(name)
        tasks = validate(m, name)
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
        require(all(key[0] in known for key in (*returned, *approved)), "board.json 提验记录含未登记成员")
        # Keep baseline totals intact. Exclude returned items only from the actionable inbox.
        active = {(r["member"], r["id"]) for r in data["changes"] + data["approved"]}
        data["returned_tasks"] = [
            t["id"] for m in data["members"] for t in m["tasks"]
            if t["status"] == "in_review" and (m["id"], t["id"]) in returned
            and (m["id"], t["id"]) not in active
        ]
    data["tasks"] = counts([t for m in data["members"] for t in m["tasks"]])
    data["acceptance"] = counts(data["scenes"])
    return data


def counts(items):
    c = collections.Counter(t["status"] for t in items)
    return {k: c[k] for k in STATUS} | {
        "total": len(items),
        "pct": round(100 * c["done"] / len(items), 1) if items else 0.0,
    }


def cell(value):
    value = html.escape(str(value), quote=False).replace("|", "&#124;")
    return (
        re.sub(r"([\\*_\[\]~\x60])", r"\\\1", value)
        .replace("\r", "")
        .replace("\n", "<br>")
    )


def markdown(d):
    explicit = d.get("explicit_reviews", False)
    held = set(d.get("returned_tasks", []))
    resolved = d.get("resolved_blockers", {})
    passed = {row["id"] for row in d.get("approved", [])}
    def display_status(task):
        if task["id"] in resolved:
            return "已解阻，待更新"
        if task["id"] in held:
            return "待重提"
        if task["id"] in passed:
            return "通过待合入"
        return STATUS[task["status"]][0]

    def review_label(tasks):
        states = collections.Counter(display_status(t) for t in tasks if t["status"] == "in_review")
        return " · ".join(f"{label} {states[label]}" for label in
                          ("待复验", "待重提", "通过待合入") if states[label]) or "—"

    lines = [
        f"# {cell(d['title'])} · 团队进度",
        "",
        f"{cell(d['generated_at'])}　{cell(d['source'])}　[打开离线看板](docs/progress/dashboard.html)",
        "",
        f"分支快照　{cell(d['base_ref'])} {d['base_hash']}　/　{cell(d['release_ref'])} {d['release_hash']}",
        "",
        "每人维护自己的进度档案。负责人同步 Git 后使用看板生成器的 `--integrated` 模式刷新本页。分支数据以生成时的本地引用为准。",
        "",
    ]

    def table(headers, rows):
        lines.append("| " + " | ".join(headers) + " |")
        lines.append("| " + " | ".join(["---"] * len(headers)) + " |")
        for row in rows:
            lines.append("| " + " | ".join(cell(v) for v in row) + " |")
        lines.append("")

    def summary(label, c):
        parts = [f"{STATUS[k][0]} {c[k]}" for k in STATUS if k != "done"]
        if explicit and label == "团队任务" and c["in_review"]:
            parts[0] = review_label(t for m in d["members"] for t in m["tasks"])
        lines.append(
            f"- **{label}**　{c['done']}/{c['total']} 已验收（{c['pct']:.1f}%）　"
            + " · ".join(parts)
        )

    summary("团队任务", d["tasks"])
    if resolved:
        lines.append(f"- **档案更正**　上列成员阻塞中有 {len(resolved)} 项已解阻，待本人更新。下方协调清单已排除。")
    if d["scenes"]:
        summary("逐场验收", d["acceptance"])
    lines.extend(["", "## 需要协调", ""])
    if d["blockers"]:
        table(
            ["优先级", "编号", "负责人 / 交接", "事项", "卡点"],
            (
                (b["priority"], b["id"], b["owner"], b["title"], b["why"])
                for b in d["blockers"]
            ),
        )
    else:
        lines.extend(["暂无阻塞。", ""])
    lines.extend(
        [
            "## 成员与分支",
            "",
            ("分支独有和落后均为提交数，提验任务单列。成员档案与场次统计只取集成记录。" if explicit
             else "待合入为成员分支独有提交数，落后为基线独有提交数。未知表示缺少可靠的 Git 数据。"),
            "",
        ]
    )
    rows = []
    for m in d["members"]:
        c, g = counts(m["tasks"]), m["_git"]
        rows.append(
            [
                m["name"],
                f"{c['done']}/{c['total']} ({c['pct']:.1f}%)",
                review_label(m["tasks"]) if explicit else c["in_review"],
                c["in_progress"],
                c["blocked"],
                c["todo"],
                f"{g['ref']} {g['hash']}",
                " · ".join(filter(None, [g["label"], g["note"]])),
            ]
        )
    table(
        [
            "成员",
            "已验收",
            "复验状态" if explicit else "待复验",
            "开发中",
            "阻塞",
            "未开始",
            "分支快照",
            "对比基线",
        ],
        rows,
    )

    lines.extend(
        [
            "## 成员提验" if explicit else "## 分支自报变动",
            "",
            ("仅列主动提验的版本。日常推送和已退回项不列入，集成统计保持原值。"
             + ("当前使用本地提验筛选。" if d.get("local_review_filter") else "")) if explicit
            else "以下仅列成员在自己分支上更新的档案，未计入上方验收数字。",
            "",
        ]
    )
    if d["changes"]:
        table(
            ["成员", "提验提交" if explicit else "档案提交", "变动", "编号", "事项", "分支说明"],
            (
                (c["owner"], c["hash"], c["kind"], c["id"], c["title"], c["detail"])
                for c in d["changes"]
            ),
        )
    else:
        lines.extend(["当前没有新的提验任务。" if explicit else "当前可比档案中未发现新增变动。", ""])
    if d.get("approved"):
        lines.extend(["## 通过待合入", ""])
        table(["成员", "任务", "已验提交", "复验依据"],
              ((r["owner"], r["id"], r["hash"], r["detail"]) for r in d["approved"]))
    if d["scenes"]:
        lines.extend([f"## 逐场验收（{len(d['scenes'])} 场）", ""])
        table(
            ["编号", "幕次", "场次", "状态", "交接", "说明"],
            (
                (
                    s["id"],
                    s["act"],
                    s["name"],
                    STATUS[s["status"]][0],
                    s["owners"],
                    details(s),
                )
                for s in d["scenes"]
            ),
        )
    lines.extend(["## 任务明细", ""])
    for m in d["members"]:
        g = m["_git"]
        lines.extend(
            [
                f"### {cell(m['name'])}",
                "",
                f"- 档案更新　{cell(m.get('updated_at', '未填写'))}　·　{cell(m.get('role', ''))}",
                f"- 最近提交　{g['hash']}　{cell(g['date'])}　{cell(g['subject'])}",
                f"- 下一步　{cell(m.get('_focus') or m.get('next_focus', '未填写'))}",
                "",
            ]
        )
        table(
            ["编号", "里程碑", "级别", "状态", "任务", "证据 / 卡点"],
            (
                (
                    t["id"],
                    t.get("milestone", "—"),
                    t.get("priority", "—"),
                    display_status(t),
                    t["title"],
                    resolved.get(t['id']) or details(t),
                )
                for t in m["tasks"]
            ),
        )
    return "\n".join(lines).rstrip() + "\n"


def details(item):
    return " · ".join(
        dict.fromkeys(
            item[k] for k in ("blocked_by", "evidence", "note") if item.get(k)
        )
    )


def publish(root, board):
    template = (
        Path(__file__).with_name("dashboard.template.html").read_text(encoding="utf-8")
    )
    require(template.count("__BOARD_DATA__") == 1, "看板模板缺少唯一数据入口")
    payload = json.dumps(board, ensure_ascii=False, allow_nan=False).replace(
        "<", "\\u003c"
    )
    files = {
        root / "PROGRESS.md": markdown(board),
        root / FOLDER / "dashboard.html": template.replace("__BOARD_DATA__", payload),
    }
    # Render both outputs and stage in the same directories before replacing any snapshot.
    staged = {}
    try:
        for dest, content in files.items():
            dest.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(
                mode="w", encoding="utf-8", dir=dest.parent, delete=False
            ) as f:
                staged[dest] = Path(f.name)
                f.write(content)
        for dest, tmp in staged.items():
            os.replace(tmp, dest)
            print(f"已生成 {dest}")
    finally:
        for tmp in staged.values():
            tmp.unlink(missing_ok=True)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path.cwd(), help="目标仓库根目录")
    cli.add_argument(
        "--base-ref", help="指定基线，例如 develop、origin/develop 或提交号"
    )
    cli.add_argument(
        "--integrated", action="store_true", help="从指定基线读取档案，忽略工作区进度"
    )
    group = cli.add_mutually_exclusive_group()
    group.add_argument("--check", action="store_true", help="只校验，不写入看板")
    group.add_argument(
        "--json", action="store_true", help="将完整快照输出到标准输出，不写入看板"
    )
    args = cli.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    root = args.root.resolve()
    try:
        data = load_board(root, args)
        if args.json:
            print(json.dumps(data, ensure_ascii=False, allow_nan=False))
            return 0
        print(
            f"{data['source']}　{len(data['members'])} 人　{data['tasks']['total']} 项任务　"
            f"{len(data['scenes'])} 场　{len(data['blockers'])} 项阻塞　{len(data['changes'])} 条{'成员提验' if data.get('explicit_reviews') else '分支变动'}"
        )
        for m in data["members"]:
            if m["_git"]["note"]:
                print(f"{m['name']}　{m['_git']['note']}", file=sys.stderr)
        for issue in data.get("review_issues", []):
            print(f"提验未入队　{issue}", file=sys.stderr)
        if not args.check:
            publish(root, data)
        return 0
    except (OSError, ValueError) as exc:
        print(f"看板未刷新　{exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
