#!/usr/bin/env python3
"""Branch ownership, personal progress and removable acceptance demos (Python 3.10+)."""
from __future__ import annotations

import argparse
import difflib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from review_requests import CATALOG, combine_report, fields, parse, request_at, require, review_policy, validate

HOOK_MARK = "# team-progress-cn managed hook"
SLUG = re.compile(r"[a-z0-9][a-z0-9_-]{0,63}")
REPORT = re.compile(r"进度报告|完成情况报告|周报|日报|阶段.*报告|(?:progress|status)[-_ ]?report", re.I)


def git(*args, allow=()):
    result = subprocess.run(["git", *args], capture_output=True)
    if result.returncode and result.returncode not in allow:
        raise ValueError(result.stderr.decode("utf8", "replace").strip() or f"git {args[0]} 失败")
    return result.stdout.decode("utf8")


def rev(ref):
    return git("rev-parse", "--verify", "--end-of-options", ref + "^{commit}").strip()


def branch():
    return git("symbolic-ref", "--quiet", "--short", "HEAD").strip()


def checked_path(path):
    require(isinstance(path, str) and not re.search(r"[\\:\x00-\x1f]", path)
            and all(s not in ("", ".", "..") and s == s.rstrip(" .") for s in path.split("/")),
            f"不安全的相对路径 {path!r}")
    return path


def policy_at(path):
    policy = parse(path.read_bytes(), path.name)
    fields(policy, ["remote", "base", "release"], path.name)
    if "godot_playtests" in policy:
        playtests = policy["godot_playtests"]
        require(isinstance(playtests, dict) and isinstance(playtests.get("exempt", []), list),
                "godot_playtests 应为对象，exempt 应为路径数组")
        for exempt in playtests.get("exempt", []):
            checked_path(exempt)
    # Accept old installations without silently turning off their delivery gate.
    if "review_board" in policy:
        require("review_config" not in policy, "请只配置一份验收记录")
        policy["review_config"] = policy.pop("review_board")
    if "review_config" in policy:
        checked_path(policy["review_config"])
    members = policy.get("members")
    require(isinstance(members, dict) and members, "未配置成员")
    ids = set()
    for name, member in members.items():
        fields(member, ["module", "id"], name)
        require(SLUG.fullmatch(member["id"]) and member["id"] not in ids, "成员编号不合法或重复")
        ids.add(member["id"])
        require(name not in (policy["base"], policy["release"]), "成员分支与主干冲突")
        require(checked_path(member["module"]) + "/" in member["allow"], f"{name} 的模块不在授权目录")
        if "godot_playtests" in policy:
            entries = member.get("game_entries", [])
            require(isinstance(entries, list) and all(checked_path(p).endswith(".tscn") for p in entries),
                    f"{name} 的 game_entries 应为 .tscn 路径数组")
            if "bridge" in member:
                bridge = member["bridge"]
                require(isinstance(bridge, dict) and isinstance(bridge.get("sources"), list)
                        and bridge["sources"] and isinstance(bridge.get("methods"), list)
                        and bridge["methods"] and all(isinstance(m, str) and m.isidentifier()
                                                      for m in bridge["methods"]), f"{name} 桥接配置不完整")
                checked_path(bridge.get("path"))
                for prefix in bridge["sources"]:
                    require(isinstance(prefix, str) and prefix.endswith("/") and checked_path(prefix[:-1]),
                            f"{name} 桥接 sources 应列目录，末尾需要 /")
        for rule in member["allow"]:
            checked_path(rule.removesuffix("/"))
            require(rule.split("/")[0] not in ("docs", ".git", ".agents", "tools", "PROGRESS.md"),
                    f"不能授权共享路径 {rule}")
    return policy


def snapshot(head):
    """Use only index entries or committed blobs, never unstaged member files."""
    raw = (git("ls-tree", "-r", "-z", head) if head else git("ls-files", "--stage", "-z"))
    return {p: meta.split()[0] for rec in raw.split("\0") if rec
            for meta, p in [rec.split("\t", 1)]}


def read_json(head, path):
    return parse(git("show", f"{head}:{path}").encode("utf8"), path)


def demos(member, files, head):
    prefix = member["module"] + "/dev_only/"
    groups = {}
    for path in files:
        if not path.startswith(prefix):
            continue
        slug, sep, _ = path[len(prefix):].partition("/")
        require(sep and SLUG.fullmatch(slug), f"临时功能须单独建目录 {path}")
        require(files[path].startswith("100"), f"临时目录不接受链接或子模块 {path}")
        groups.setdefault(slug, []).append(checked_path(path))
    for slug, paths in groups.items():
        folder = prefix + slug + "/"
        manifest = folder + "manifest.json"
        require(manifest in paths, f"临时功能缺登记 {manifest}")
        info = read_json(head, manifest)
        fields(info, ["purpose", "entry"], manifest)
        entry = folder + checked_path(info["entry"])
        require(entry in paths and entry != manifest, f"临时入口未提交 {entry}")
        yield member["id"] + "/" + slug, (info["purpose"], entry, folder, paths)


def check_links(head, worktree=False):
    # Godot may serialize a resource inside the same demo with a full res:// path.
    source = ["--untracked"] if worktree else ([head] if head else ["--cached"])
    hits = git("grep", "-I", "-z", "-F", "-e", "dev_only/", *source, "--",
               "*.gd", "*.tscn", "*.tres", "*.gdshader", "*.cs", "*.py", "*.js", "*.ts",
               "*.godot", "*.cfg", "*.json", ":(exclude).agents/**", ":(exclude)tools/**",
               ":(exclude)docs/**", allow=(1,))
    bad = set()
    for row in hits.splitlines():
        path, _, line = row.partition("\0")
        path = path.removeprefix(head + ":")
        match = re.match(r"^(.+?/dev_only/[^/]+/)", path)
        if match:
            line = line.replace(match[1], "")
        if "dev_only/" in line:
            bad.add(path)
    require(not bad, "正式文件或其他自测包引用了临时入口，请先解除依赖\n" + "\n".join(sorted(bad)))


def tracked_text(files, head, path):
    require(files.get(checked_path(path), "").startswith("100"), f"缺少已跟踪的普通文件 {path}")
    return git("show", f"{head}:{path}").lstrip("\ufeff")


def scene_scripts(files, head, entry, standalone):
    """Check serialized structure only. Never execute a contributor's code in a hook."""
    require(entry.endswith(".tscn"), f"需要可直接运行的 Godot .tscn 场景，不能用脚本或报告代替 {entry}")
    scene = tracked_text(files, head, entry)
    for parent in Path(entry).parents:
        require((parent / ".gdignore").as_posix() not in files, f"Godot 忽略了场景目录 {entry}")
    nodes = re.findall(r"^\[node [^\n]*\]", scene, re.M)
    require(re.search(r"^\[gd_scene[ \]]", scene, re.M) and nodes and "parent=" not in nodes[0],
            f"场景缺少 Godot 场景头或根节点 {entry}")
    resources = {}
    for line in re.findall(r"^\[ext_resource [^\n]*\]", scene, re.M):
        attrs = dict(re.findall(r'(\w+)="([^"]+)"', line))
        path = attrs.get("path", "").removeprefix("res://")
        require(files.get(checked_path(path), "").startswith("100"), f"{entry} 缺少场景引用 {path}")
        resources[attrs.get("id")] = (attrs.get("type"), path)
    scripts = []
    for rid in re.findall(r'^script\s*=\s*ExtResource\("([^"]+)"\)', scene, re.M):
        kind, path = resources.get(rid, (None, None))
        require(kind == "Script", f"{entry} 的脚本引用 {rid} 无效")
        scripts.append(path)
    instances = re.findall(r'\binstance=ExtResource\("([^"]+)"\)', "\n".join(nodes))
    for rid in instances:
        require(resources.get(rid, (None,))[0] == "PackedScene", f"{entry} 的子场景引用 {rid} 无效")
    if standalone:
        visible = re.search(r'\btype="(?:\w*(?:2D|3D)|TextureRect|AnimatedSprite\w*|AudioStreamPlayer)"',
                            "\n".join(nodes[1:]))
        require(instances or (visible and scripts), f"{entry} 只有空壳或面板，需可操作的场景对象和脚本")
    return scripts


def playtest_coverage(config, owner, files, head, paths, report, packages):
    """Match each gameplay change to a live route or the owner's disposable scene."""
    info_ext = (".md", ".mdx", ".doc", ".docx", ".pdf", ".uid", ".import")
    changed = {p for p in paths if p != report and "/dev_only/" not in p
               and not p.lower().endswith(info_ext) and p not in config.get("exempt", [])}
    covered = set()
    entries = owner.get("game_entries", [])

    def inspect(record, entry, source, standalone):
        fields(record, ["steps", "expected", "retry"], source)
        targets = record.get("covers")
        require(isinstance(targets, list) and targets, f"{source} 的 covers 要列出本次功能文件")
        for p in targets:
            checked_path(p)
            require("/dev_only/" not in p and not re.search(r"[*?\[\]]", p)
                    and any(p.startswith(r) if r.endswith("/") else p == r for r in owner["allow"]),
                    f"{source} 的 covers 必须是本人模块内的具体功能文件 {p}")
        scripts = scene_scripts(files, head, entry, standalone)
        bridge = owner.get("bridge")
        if standalone and bridge and any(p.startswith(tuple(bridge["sources"])) for p in targets):
            # A direct bridge reference is a preflight check, not proof of live behavior.
            dependency = checked_path(bridge["path"])
            require(files.get(dependency, "").startswith("100"), f"缺少正式桥接 {dependency}")
            pattern = r'\b(?:preload|load)\s*\(\s*["\x27]res://' + re.escape(dependency) + r'["\x27]\s*\)'
            methods = "|".join(re.escape(m) for m in bridge["methods"])
            def invokes_bridge(script):
                code = re.sub(r"(?m)#.*$", "", tracked_text(files, head, script))
                names = re.findall(r"\b(\w+)\s*:?=\s*" + pattern, code)
                receivers = [pattern, *[re.escape(n) for n in names]]
                return any(re.search(r"\b" + receiver + rf"\s*\.\s*(?:{methods})\s*\(", code)
                           for receiver in receivers)
            require(any(invokes_bridge(script) for script in scripts),
                    f"{entry} 挂载的脚本必须加载并调用正式桥接 res://{dependency} ({methods})")
        touched = changed.intersection(targets)
        covered.update(touched)
        if touched:
            print(f"待实机复验 {entry} · {record['steps']} · {record['expected']} · {record['retry']}")

    for _, entry, folder, _ in packages:
        manifest = folder + "manifest.json"
        inspect(read_json(head, manifest), entry, manifest, True)

    if report in files and (changed or report in paths):
        routes = read_json(head, report).get("playtests", [])
        require(isinstance(routes, list), f"{report} 的 playtests 应为数组")
        for route in routes:
            require(isinstance(route, dict), f"{report} 的每项 playtests 应为对象")
            fields(route, ["entry"], report)
            require(route["entry"] in entries, f"{report} 未核准的实机入口 {route['entry']}，请自建独立场景")
            inspect(route, route["entry"], report, False)
    missing = sorted(changed - covered)
    options = (f"在 {report} 的 playtests 登记可实玩的入口 {'、'.join(entries)}，或" if entries else "")
    require(not missing, "待补实机场景，以下改动没有对应试玩入口\n" + "\n".join(missing)
            + f"\n请{options}在 {owner['module']}/dev_only/<功能名>/ 提交 .tscn 和 manifest.json"
            + "（purpose、entry、covers、steps、expected、retry）。验收面板和日志不能代替实机。")


def validate_delta(policy, name, base, head="", *, delivery=True):
    require(name in policy["members"], f"未登记的成员分支 {name}，请负责人核实")
    owner = policy["members"][name]
    report = f"docs/progress/{owner['id']}.json"
    trees = [base, head] if head else ["--cached", base]
    paths = git("diff", "--no-renames", "--name-only", "-z", *trees, "--").split("\0")[:-1]
    files = snapshot(head)
    errors = []
    for path in paths:
        checked_path(path)
        allowed = path == report or any(
            path.startswith(rule) if rule.endswith("/") else path == rule for rule in owner["allow"])
        if not allowed:
            errors.append(f"越界 {path}")
        elif path in files and not files[path].startswith("100"):
            errors.append(f"拒绝链接或子模块 {path}")
        elif path in files and path.lower().endswith((".md", ".mdx", ".doc", ".docx", ".pdf")):
            if REPORT.search(path.split("/")[-1]):
                errors.append(f"进度只写 {report}，不能另建报告 {path}")
            elif not path.startswith(owner["module"] + "/docs/"):
                errors.append(f"交接资料请移到 {owner['module']}/docs/，当前为 {path}")
        if "/dev_only/" in path and not path.startswith(owner["module"] + "/dev_only/"):
            errors.append(f"临时功能只放 {owner['module']}/dev_only/ 下的独立子目录")
    require(not errors, name + "\n" + "\n".join(errors) + "\n允许 " + " ".join(owner["allow"] + [report]))
    if report in paths:
        require(report in files, f"不能删除 {report}")
        raw = read_json(head, report)
        definitions = f"{CATALOG}/{owner['id']}.json"
        # Catalog files are outside member permissions, even during a merge.
        catalog = read_json(base, definitions) if definitions in files else None
        data = combine_report(raw, report, catalog)
        require(data["id"] == owner["id"] and data["branch"] == name, f"{report} 身份或分支不匹配")
        previous = read_json(base, report) if report in snapshot(base) else None
        if catalog is not None and previous is not None:
            current = {t["id"]: t for t in raw["tasks"]}
            archived = {t["id"] for t in catalog.get("archived_tasks", [])}
            prior_rows = {t["id"]: t for t in previous["tasks"]}
            require(prior_rows.keys() <= current.keys(), f"{report} 不可删除已有进度，归档由负责人操作")
            for code in archived:
                require(current.get(code) == prior_rows.get(code), f"{code} 不可改写已归档记录")
            for code, task in prior_rows.items():
                if task["status"] == "done" and current[code] != task:
                    require(current[code]["status"] == "in_review", f"{code} 已验项只能按原编号重新提验")
        if "review_config" in policy:
            old_tasks = combine_report(previous, report, catalog)["tasks"] if previous is not None else []
            prior = {t["id"]: t for t in old_tasks}
            for task in data["tasks"]:
                old = prior.get(task["id"])
                if task["status"] == "done":
                    require(old == task, f"{task['id']} 成员不能自行标完成或改写已验结果，请用 in_review 提验")
                if task["status"] == "in_review" and old != task:
                    fields(task, ["evidence"], task["id"])
        for task in data["tasks"]:
            for link in re.findall(r"(?<![\w./])(?:[\w.-]+/)*docs/[\w./-]+\.md", task.get("evidence", "")):
                require(link in files, f"{task['id']} 证据路径失效 {link}，请改为现路径或历史提交号")
    if "review_config" in policy and not delivery:
        if paths:
            check_links(head)
        print(f"日常提交通过 {name} · {len(paths)} 个变更路径，未提验")
        return
    packages = [item for _, item in demos(owner, files, head)]
    if paths:
        if "godot_playtests" in policy:
            playtest_coverage(policy["godot_playtests"], owner, files, head, paths, report, packages)
        check_links(head)
    print(f"通过 {name} · {len(paths)} 个变更路径")


def review(policy, name, head, base=None, target=None, *, delivery=True):
    require(target in (None, policy["base"]), "成员只能合入 " + policy["base"])
    base = rev(base or policy["remote"] + "/" + policy["base"])
    head = rev(head)
    ancestor = git("merge-base", base, head).strip()
    validate_delta(policy, name, ancestor, head, delivery=delivery)
    if "review_config" in policy and delivery:
        code = submission_task(head)
        require(code, "正式提验的提交标题应为 提验 任务编号")
        owner = policy["members"][name]
        request_at(Path.cwd(), owner["id"] + ".json", dict(owner, branch=name), head, code)
        if policy.get("delivery_plan"):
            # 以当前集成任务表为准，旧分支不能用已停用的编号提验。
            catalog = read_json(base, f"{CATALOG}/{owner['id']}.json")
            require(any(t["id"] == code for t in catalog["tasks"]), f"{code} 已停用或不属于本人")


def check_plan(policy, ref):
    """对暂存区或要推送的提交整体核对，禁止混入未暂存的修正。"""
    if not policy.get("delivery_plan"):
        return
    from team_plan import PLAN, validate_plan
    config = read_json(ref, policy["review_config"])
    require(policy["delivery_plan"] == config.get("delivery_plan") == PLAN, "缺少受管排期配置")
    profiles = []
    for name in config["members"]:
        checked_path(name)
        report = read_json(ref, f"docs/progress/{name}")
        catalog = None if report.get("branch") == policy["base"] else read_json(ref, f"{CATALOG}/{name}")
        profiles.append(combine_report(report, name, catalog))
    require({p["branch"]: p["id"] for p in profiles if p["branch"] != policy["base"]}
            == {b: m["id"] for b, m in policy["members"].items()}, "分工和分支权限不一致")
    scenes = []
    if config.get("scene_count"):
        path = "docs/progress/story_scenes.json"
        scenes = validate(read_json(ref, path), path, is_scene=True)
        require(len(scenes) == config["scene_count"], "场次数量与验收配置不一致")
    validate_plan(read_json(ref, PLAN), profiles, scenes)


def staged(policy):
    name = branch()
    if name == policy["base"]:
        # Check the index, including newly assigned tasks without progress yet.
        changed = set(git("diff", "--cached", "--name-only", "-z", "--", CATALOG, "docs/progress").split("\0"))
        if any(changed):
            check_plan(policy, "")
        for ref, owner in policy["members"].items():
            filename = owner["id"] + ".json"
            spec = f"{CATALOG}/{filename}"
            report = "docs/progress/" + filename
            if spec in changed or (report in changed and spec in snapshot("")):
                data = combine_report(read_json("", report), report, read_json("", spec))
                require(data["id"] == owner["id"] and data["branch"] == ref, f"{spec} 身份或分支不匹配")
        return
    if name == policy["release"]:
        return
    base = "HEAD"
    incoming = git("rev-parse", "-q", "--verify", "MERGE_HEAD", allow=(1,)).strip()
    if incoming:
        upstream = rev(policy["remote"] + "/" + policy["base"])
        require(git("merge-base", upstream, incoming).strip() == incoming, "成员只能同步集成分支")
        base = incoming
    validate_delta(policy, name, base, delivery=False)


def submission_task(sha):
    match = re.fullmatch(r"提验\s+(\S+)", git("log", "-1", "--format=%s", sha).strip())
    return match[1] if match else None


def check_approval(policy, parent, sha, expected=None):
    """Read approvals from the trusted integration parent, never the incoming tree."""
    queue = review_policy(read_json(parent, policy["review_config"]))
    require(queue is not None, "集成基线缺少 review_queue")
    returned, approved, _ = queue
    code = submission_task(sha)
    require(code, "合入必须指向提验提交，不能带入之后的普通推送")
    names = [b for b, m in policy["members"].items() if (m["id"], code, sha) in approved]
    require(len(names) == 1, f"{code} 版本 {sha[:7]} 缺少负责人实测通过记录")
    name = names[0]
    require(expected in (None, name), f"提验版本属于 {name}")
    owner = policy["members"][name]
    # Earlier requests with different IDs are part of the same incoming history.
    # Do not merge through a second, still-unreviewed task.
    requests = git("log", "--first-parent", "--no-merges", "--format=%H %s",
                   "--grep=^提验", f"{parent}..{sha}")
    seen = set()
    for line in requests.splitlines():
        commit, _, subject = line.partition(" ")
        match = re.fullmatch(r"提验\s+(\S+)", subject)
        if not match or match[1] in seen:
            continue
        task = match[1]
        seen.add(task)
        require((owner["id"], task, commit) in approved,
                f"同一分支还包含未通过的提验 {task} {commit[:7]}，先分离改动或复验")
        stop = returned.get((owner["id"], task))
        if stop:
            require(stop != commit and git("merge-base", stop, commit).strip() == stop,
                    f"{task} {commit[:7]} 已退回或历史已变化")
        request_at(Path.cwd(), owner["id"] + ".json", dict(owner, branch=name), commit, task)
    require(code in seen, "提验版本已经合入或不是独立提交")
    review(policy, name, sha, parent)
    return name


def release_check(policy, old, new, base):
    require(old.strip("0") and git("rev-list", "--parents", "-1", new).split()[1:] == [old, base],
            "main 只接收当前 develop 的 --no-ff 发布合并")
    require(git("rev-parse", f"{new}^{{tree}}") == git("rev-parse", f"{base}^{{tree}}"),
            "发布内容与已测 develop 不一致")


def verify_merge_tree(parent, proposed, merged):
    """Keep unrelated upstream work and require the exact reviewed files."""
    def changed(left, right):
        names = git("diff", "--name-only", "--no-renames", "-z", left, right, "--")
        return set(filter(None, names.split("\0")))

    ancestor = git("merge-base", parent, proposed).strip()
    expected = changed(ancestor, proposed)
    actual = changed(parent, merged)
    unexpected = (actual - expected) | (expected & changed(proposed, merged))
    require(not unexpected, "合并内容与实测版本不一致，请同步后重提：" + ", ".join(sorted(unexpected)))


def merged_changes(policy, old, new):
    """Check the actual integrated changes, including conflict resolutions."""
    if not old.strip("0"):
        return
    if "review_config" in policy:
        require(not git("log", "--first-parent", "--no-merges", "--grep=^提验 ", "--format=%H",
                        old + ".." + new).strip(), "禁止直接快进提验分支，请按已验提交 --no-ff 合入")
    for line in git("rev-list", "--first-parent", "--merges", "--parents", old + ".." + new).splitlines():
        commit, parent, *others = line.split()
        require(len(others) == 1, "请一次只集成一名成员")
        if "review_config" in policy:
            name = check_approval(policy, parent, others[0])
            verify_merge_tree(parent, others[0], commit)
            validate_delta(policy, name, parent, commit)
            continue
        refs = git("for-each-ref", "--format=%(refname:short)", "--points-at", others[0]).splitlines()
        if any(ref in refs for ref in (policy["remote"] + "/" + policy["base"], policy["release"],
                                      policy["remote"] + "/" + policy["release"])):
            continue
        names = [n for n in policy["members"] if n in refs or policy["remote"] + "/" + n in refs]
        require(len(names) == 1, f"无法唯一识别合入分支 {others[0]}，请核实该提交的成员引用")
        review(policy, names[0], others[0], parent)
        validate_delta(policy, names[0], parent, commit)


def push(policy):
    leads = (policy["base"], policy["release"])
    current = branch()
    updates = [line.split() for line in sys.stdin]
    pending = {dest: sha for _, sha, dest, _ in updates}
    for local, sha, dest, old in updates:
        if dest.startswith("refs/tags/") and current in leads and local.startswith("refs/tags/"):
            continue
        require(dest.startswith("refs/heads/") and sha.strip("0"), "禁止代推其他引用或删除分支")
        name = dest.removeprefix("refs/heads/")
        require(local == dest and (current == name or current in leads), "禁止跨分支推送")
        if name == policy["base"]:
            check_plan(policy, sha)
            merged_changes(policy, old, sha)
        elif name == policy["release"]:
            if "review_config" in policy:
                base = pending.get("refs/heads/" + policy["base"]) or rev(policy["remote"] + "/" + policy["base"])
                release_check(policy, old, sha, base)
        else:
            delivery = "review_config" not in policy or bool(submission_task(sha))
            # A coordinated push can include a migration on develop and its
            # descendant member syncs. Validate against that exact new base.
            base = pending.get("refs/heads/" + policy["base"]) if current in leads else None
            review(policy, name, sha, base=base, delivery=delivery)


def safe_file(relative):
    root = Path.cwd()
    path = root / checked_path(relative)
    require(path.resolve(strict=True) == path.absolute() and path.is_file()
            and not any(p.is_symlink() or (getattr(p.stat(), "st_file_attributes", 0) & 0x400)
                        for p in (path, *path.parents) if p.is_relative_to(root)),
            f"拒绝链接、重解析点或普通文件以外的目标 {relative}")
    return path


def clean(paths):
    dirty = git("--literal-pathspecs", "status", "--porcelain", "--untracked-files=all", "--ignored",
                "--", *paths)
    require(not dirty, "清理范围有未提交、新增或忽略的文件，已停止\n" + dirty)


def cleanup(policy, args):
    files = snapshot("HEAD")
    packages = {}
    for member in policy["members"].values():
        packages.update(demos(member, files, "HEAD"))
    registry = policy.get("legacy")
    legacy = parse(safe_file(registry).read_bytes(), registry) if registry else {}
    if args.command == "list":
        for key, (purpose, entry, _, _) in packages.items():
            print(key, purpose, entry)
        for key, item in legacy.items():
            print(key, item["purpose"])
        print(f"共 {len(packages) + len(legacy)} 项，按 HEAD 读取独立包")
        return
    key = args.id
    targets = list(legacy) if key == "legacy/all" else [key]
    require(key in packages or (targets and all(k in legacy for k in targets)), f"未登记 {key}，请先执行 list")
    if args.apply:
        require(args.accepted and branch() == policy["base"], "仅负责人明确验收通过后在集成分支加 --accepted --apply")
    remove, updates = [], {}
    if key in packages:
        _, _, folder, paths = packages[key]
        clean([folder])
        check_links("HEAD")
        check_links("", worktree=True)
        remove = [safe_file(p) for p in paths]
        for p in paths:
            print("删除", p)
    else:
        edits = [edit for item in targets for edit in legacy.pop(item)["edits"]]
        for edit in edits:
            name = checked_path(edit["path"])
            require(files.get(name, "").startswith("100") and name != registry, f"非普通受控文件 {name}")
            path = safe_file(name)
            text = updates.get(path, path.read_text(encoding="utf8"))
            old = edit["old"]
            require(old and text.count(old) == 1, f"{name} 内容已变，请重新核对清理范围")
            updates[path] = text.replace(old, edit["new"], 1)
        if args.apply:
            require(registry in files, "清理登记须先纳入版本管理")
            clean([registry, *{edit["path"] for edit in edits}])
        for path, text in updates.items():
            name = path.relative_to(Path.cwd()).as_posix()
            print("".join(difflib.unified_diff(path.read_text(encoding="utf8").splitlines(True),
                                              text.splitlines(True), name, name, n=1)))
        print("移除登记", registry, key)
        updates[safe_file(registry)] = json.dumps(legacy, ensure_ascii=False, indent=2) + "\n"
    if not args.apply:
        print("仅预览，未写入。负责人验收通过后加 --accepted --apply")
        return
    for path, text in updates.items():
        newline = "\r\n" if b"\r\n" in path.read_bytes() else "\n"
        path.write_text(text, encoding="utf8", newline=newline)
    for path in remove:
        path.unlink()
    print(f"已清理 {key}，未暂存或提交。请核对 git diff 并复测。")


def install(policy_path, policy):
    # Never load the feature branch's own policy or script during a hook.
    require(branch() == policy["base"], "请从可信的集成分支安装检查")
    require(not git("config", "--get", "core.hooksPath", allow=(1,)).strip(),
            "已有 core.hooksPath，请负责人手动串联，未覆盖")
    hooks = Path(git("rev-parse", "--git-common-dir").strip()).resolve() / "hooks"
    managed = hooks / "team-progress-cn"
    require(not hooks.is_symlink() and not managed.is_symlink(), "拒绝通过符号链接安装")
    scripts = {"pre-commit": "staged", "pre-push": "push"}
    for hook in scripts:
        dest = hooks / hook
        require(not dest.is_symlink() and (not dest.exists() or HOOK_MARK in dest.read_text("utf8").splitlines()),
                f"已存在其他 {hook}，未覆盖")
    managed.mkdir(parents=True, exist_ok=True)
    for source in (HERE / "team_guard.py", HERE / "review_requests.py", HERE / "team_plan.py", policy_path):
        target = managed / ("team_policy.json" if source == policy_path else source.name)
        require(not target.is_symlink(), f"拒绝覆盖链接 {target}")
        shutil.copyfile(source, target)
    for hook, command in scripts.items():
        dest = hooks / hook
        dest.write_text(f'#!/bin/sh\n{HOOK_MARK}\n'
                        'dir="$(dirname "$0")/team-progress-cn"\n'
                        'exec python -I -B -X utf8 "$dir/team_guard.py" --policy "$dir/team_policy.json" '
                        + command + '\n', encoding="utf8", newline="\n")
        dest.chmod(0o755)
    print(f"已安装本仓库的 pre-commit、pre-push → {hooks}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default=".")
    parser.add_argument("--policy", default="tools/team_policy.json")
    sub = parser.add_subparsers(dest="command", required=True)
    for command in ("install", "staged", "push", "list"):
        sub.add_parser(command)
    check = sub.add_parser("check")
    check.add_argument("--branch", required=True)
    check.add_argument("--head", default="HEAD")
    check.add_argument("--base")
    check.add_argument("--target")
    check.add_argument("--approved", action="store_true", help="合入前核对负责人实测通过的确切版本")
    delete = sub.add_parser("cleanup")
    delete.add_argument("id")
    delete.add_argument("--accepted", action="store_true")
    delete.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    os.chdir(args.root)
    require(Path(git("rev-parse", "--show-toplevel").strip()).resolve() == Path.cwd(),
            "请在项目根目录运行或指定 --root")
    policy_path = Path(args.policy).resolve()
    policy = policy_at(policy_path)
    if args.command == "install":
        install(policy_path, policy)
    elif args.command == "check":
        if args.approved:
            require("review_config" in policy, "本项目没有启用负责人验收")
            require(args.target in (None, policy["base"]), "成员只能合入 " + policy["base"])
            base = rev(args.base or policy["remote"] + "/" + policy["base"])
            check_approval(policy, base, rev(args.head), args.branch)
        else:
            review(policy, args.branch, args.head, args.base, args.target)
    elif args.command == "staged":
        staged(policy)
    elif args.command == "push":
        push(policy)
    else:
        cleanup(policy, args)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, KeyError, TypeError) as exc:
        sys.exit(f"团队检查未通过 · {exc}")
