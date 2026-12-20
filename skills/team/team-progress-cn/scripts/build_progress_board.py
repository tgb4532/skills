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


def inspect_branch(root, name, member, data, base_sha, remote, shallow):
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
        badges.append(f"待合入 {ahead}")
    if behind:
        badges.append(f"落后 {behind}")
    info.update(unmerged=ahead, behind=behind, label=" · ".join(badges) or "已同步")
    if ref == branch:
        info["note"] = "仅有本地分支"
    if ahead:
        try:
            data["changes"].extend(report_changes(root, name, member, head, base_sha))
        except ValueError as exc:
            info["note"] = f"自报未计入，{exc}"


def load_board(root, args):
    folder = root / FOLDER
    config = {}
    if (folder / CONFIG).is_file() and not (args.integrated and args.base_ref):
        config = parse((folder / CONFIG).read_bytes(), CONFIG)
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
    ids = {}
    shallow = query(root, "rev-parse", "--is-shallow-repository") == "true"
    for name in roster:
        m = read(name)
        tasks = validate(m, name)
        for code in [m["id"], *(t["id"] for t in tasks)]:
            require(code not in ids, f"{name} 编号 {code} 与 {ids.get(code)} 重复")
            ids[code] = name
        inspect_branch(root, name, m, data, base_sha, remote, shallow)
        data["members"].append(m)
        for t in tasks:
            if t["status"] == "blocked":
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
        lines.append(
            f"- **{label}**　{c['done']}/{c['total']} 已验收（{c['pct']:.1f}%）　"
            + " · ".join(parts)
        )

    summary("团队任务", d["tasks"])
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
            "待合入为成员分支独有提交数，落后为基线独有提交数。未知表示缺少可靠的 Git 数据。",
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
                c["in_review"],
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
            "待复验",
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
            "## 分支自报变动",
            "",
            "以下仅列成员在自己分支上更新的档案，未计入上方验收数字。",
            "",
        ]
    )
    if d["changes"]:
        table(
            ["成员", "档案提交", "变动", "编号", "事项", "分支说明"],
            (
                (c["owner"], c["hash"], c["kind"], c["id"], c["title"], c["detail"])
                for c in d["changes"]
            ),
        )
    else:
        lines.extend(["当前可比档案中未发现新增变动。", ""])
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
                f"- 下一步　{cell(m.get('next_focus', '未填写'))}",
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
                    STATUS[t["status"]][0],
                    t["title"],
                    details(t),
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
            f"{len(data['scenes'])} 场　{len(data['blockers'])} 项阻塞　{len(data['changes'])} 条分支变动"
        )
        for m in data["members"]:
            if m["_git"]["note"]:
                print(f"{m['name']}　{m['_git']['note']}", file=sys.stderr)
        if not args.check:
            publish(root, data)
        return 0
    except (OSError, ValueError) as exc:
        print(f"看板未刷新　{exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
