#!/usr/bin/env python3
"""Static, client-specific skill preflight. Never execute code being inspected."""

from __future__ import annotations

import argparse
import ast
import contextlib
import hashlib
import json
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path
from urllib.parse import unquote

# Keep the existing cache location and key format across upgrades.
HOME = Path.home()
LOCAL = HOME / ".gemini/config/local-stats"
CODEX = Path(os.environ.get("CODEX_HOME") or HOME / ".codex").expanduser()
CLAUDE = Path(os.environ.get("CLAUDE_CONFIG_DIR") or HOME / ".claude").expanduser()
ROOTS = {
    "codex": [HOME / ".agents/skills", CODEX / "skills", CODEX / "skills/.system"],
    "antigravity": [
        HOME / ".gemini/config/skills",
        HOME / ".gemini/skills",
        HOME / ".gemini/antigravity/skills",
    ],
    "claude": [CLAUDE / "skills"],
    "cursor": [HOME / ".cursor/skills"],
}
PROJECT_DIRS = {
    "antigravity": ".agent/skills",
    "claude": ".claude/skills",
    "cursor": ".cursor/skills",
    "codex": ".codex/skills",
}
FIELDS = re.compile(
    r"^([a-zA-Z][\w-]*):[ \t]*([^\n]*(?:\n[ \t]+[^\n]*)*)", re.MULTILINE
)


def digest(*parts):
    payload = json.dumps(parts, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(payload.encode()).hexdigest()[:32]


def private_path(path):
    """Compatibility receipts must stay private, even in a linked home directory."""
    if path.is_symlink() or (path.is_file() and path.stat().st_nlink > 1):
        raise ValueError("兼容性记录不支持文件链接")
    path = path.resolve()
    if any(
        d.name.lower() == ".git"
        or (d / ".git").exists()
        or ((d / "HEAD").is_file() and (d / "objects").is_dir())
        for d in path.parents
    ):
        raise ValueError("兼容性记录不能位于 Git 仓库内")
    return path


@contextlib.contextmanager
def exclusive(path):
    """Serialize read-modify-write for the same client on this machine."""
    target = private_path(path.with_suffix(".lock"))
    target.parent.mkdir(exist_ok=True, parents=True, mode=0o700)
    with target.open("a+b") as f:
        if os.name == "nt":
            import msvcrt

            if not f.tell():
                f.write(b"0")
                f.flush()
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def atomic(path, content):
    path = private_path(path)
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(
            "w", dir=path.parent, encoding="utf8", delete=False
        ) as f:
            tmp = Path(f.name)
            f.write(content)
        os.replace(tmp, path)
    finally:
        if tmp:
            tmp.unlink(missing_ok=True)


def field(raw):
    if raw[:1] in ("|", ">"):
        raw = raw.partition("\n")[2]
    return raw.strip().strip("'\"").strip()


def inspect_skill(folder):
    errors, warnings = [], []
    manifest = (folder / "SKILL.md").read_text(encoding="utf-8-sig")
    match = re.match(r"---[ \t]*\n(.*?)\n---[ \t]*(?:\n|$)", manifest, re.DOTALL)
    if not match:
        return ["缺少 SKILL.md 文件头"], []
    meta = {k: field(v) for k, v in FIELDS.findall(match[1])}
    if meta.get("name") != folder.name:
        if meta.get("name") and "plugins/cache/" in folder.as_posix():
            warnings.append(f"插件提供的名称为 {meta['name']}，按客户端标识调用")
        else:
            errors.append("name 与技能目录名不一致")
    if meta.get("description", "").casefold() in ("", "null", "~"):
        errors.append("缺少 description")
    body = manifest[match.end() :].strip()
    if not body:
        errors.append("缺少操作说明")
    # Ignore examples in fenced code. Only check literal local resource links.
    prose = re.sub(r"(?ms)^```.*?^```[^\n]*", "", body)
    for link in set(re.findall(r"\]\(([^)\s]+)\)", prose)):
        rel = unquote(link.partition("#")[0])
        if (
            not rel
            or re.match(r"^(?:[a-zA-Z][\w+.-]*:|[/\\~$])", rel)
            or any(c in rel for c in "*<>{}")
        ):
            continue
        if not (folder / rel).exists():
            errors.append(f"相对引用不存在 {rel}")
    for script in sorted((folder / "scripts").glob("*.py")):
        if script.stat().st_size > 1024 * 1024:
            warnings.append(f"脚本过大，跳过语法分析 {script.name}")
            continue
        try:
            ast.parse(script.read_bytes(), filename=script.name)
        except (SyntaxError, ValueError) as exc:
            errors.append(f"脚本语法 {script.name} {exc}")
    if re.search(r"(?i)\b[A-Z]:[\\/]Users[\\/][^<\s]+", prose):
        warnings.append("包含固定用户路径，换机器时请核对")
    if folder.name == "godot-scene-art-cn" and not (
        os.environ.get("GODOT_BIN") or shutil.which("godot")
    ):
        warnings.append("调用烘焙工具时需提供 --godot 或 GODOT_BIN")
    return errors, warnings


def default_roots(client):
    roots = list(ROOTS.get(client, [HOME / ".agents/skills"]))
    base = {"codex": CODEX, "claude": CLAUDE}.get(client)
    if base is not None:
        roots.extend(sorted((base / "plugins/cache").glob("*/*/*/skills")))
    cwd = Path.cwd().resolve()
    root = next((p for p in (cwd, *cwd.parents) if (p / ".git").exists()), cwd)
    roots.extend([root / ".agents/skills", root / PROJECT_DIRS.get(client, ".skills")])
    if client == "antigravity":
        roots.append(root / ".gemini/skills")
    return roots


def check(client, roots, full):
    path = private_path(LOCAL / f"compat-{digest(client)}.json")
    result = {
        "client": client,
        "checked": [],
        "skipped": [],
        "errors": [],
        "warnings": [],
    }
    with exclusive(path):
        try:
            cache = json.loads(path.read_bytes())
            if not isinstance(cache, dict) or cache.get("version") != 1:
                cache = {}
        except (FileNotFoundError, ValueError, UnicodeError):
            cache = {}
        passed = set(cache.get("passed", []))
        seen = set()
        for root in roots:
            root = root.expanduser()
            if root.name == "SKILL.md":
                root = root.parent
            folders = (
                [root]
                if (root / "SKILL.md").is_file()
                else sorted(x.parent for x in root.glob("*/SKILL.md") if x.is_file())
            )
            for folder in folders:
                key = digest(
                    client, os.path.normcase(str(folder.resolve())), folder.name
                )
                if key in seen:
                    continue
                seen.add(key)
                # The key deliberately omits content and modification time. Ordinary
                # edits are covered by release tests, not repeated first-use checks.
                if not full and key in passed:
                    result["skipped"].append(folder.name)
                    continue
                result["checked"].append(folder.name)
                passed.discard(key)
                try:
                    errors, warnings = inspect_skill(folder)
                except (OSError, ValueError, RecursionError) as exc:
                    errors, warnings = [str(exc)], []
                for kind, items in (("errors", errors), ("warnings", warnings)):
                    result[kind].extend(f"{folder.name}　{item}" for item in items)
                if not errors:
                    passed.add(key)
        if not seen and not result["checked"]:
            result["warnings"].append("没有发现技能，请用 --root 指定安装目录")
        data = {"version": 1, "passed": sorted(passed)}
        if data != cache:
            atomic(path, json.dumps(data))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--client",
        required=True,
        help="codex / antigravity / claude / cursor 或其他稳定标识",
    )
    parser.add_argument(
        "--root",
        type=Path,
        action="append",
        help="指定技能父目录或单项技能，可重复，取代默认路径",
    )
    parser.add_argument(
        "--full", action="store_true", help="明确要求重新检查全部技能时使用"
    )
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    client = args.client.strip().casefold()
    if not client:
        parser.error("请指定客户端")
    if os.name == "posix":
        os.umask(0o077)
    try:
        data = check(client, args.root or default_roots(client), args.full)
    except (OSError, ValueError, RuntimeError) as exc:
        data = {
            "client": client,
            "errors": [str(exc)],
            "warnings": [],
            "checked": [],
            "skipped": [],
        }
    if args.json:
        print(json.dumps(data, ensure_ascii=False))
    else:
        print(
            f"{client}　检查 {len(data['checked'])} 个　已检跳过 {len(data['skipped'])} 个　错误 {len(data['errors'])} 个"
        )
        for msg in data["errors"] + data["warnings"]:
            print(msg)
    return int(bool(data["errors"]))


if __name__ == "__main__":
    sys.exit(main())
