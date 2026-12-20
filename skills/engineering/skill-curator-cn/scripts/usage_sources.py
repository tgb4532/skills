"""Local-only discovery, streaming JSONL readers and resumable usage import."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re
from collections import Counter
from pathlib import Path, PurePosixPath
from urllib.parse import unquote

from usage_events import consume

HOME = Path.home()
LOCAL = HOME / ".gemini/config/local-stats"
DEFAULT_LOG = LOCAL / "skill-usage.jsonl"
CODEX = Path(os.environ.get("CODEX_HOME") or HOME / ".codex").expanduser()
CLAUDE = Path(os.environ.get("CLAUDE_CONFIG_DIR") or HOME / ".claude").expanduser()
CLIENTS = ("codex", "antigravity", "claude", "cursor")
SKILL_DIRS = (
    ".agents/skills",
    ".codex/skills",
    ".gemini/skills",
    ".gemini/config/skills",
    ".gemini/antigravity/skills",
    ".agent/skills",
    ".claude/skills",
    ".cursor/skills",
)
ROOTS = (
    ("codex", CODEX / "sessions", "**/rollout-*.jsonl"),
    ("codex", CODEX / "archived_sessions", "**/rollout-*.jsonl"),
    (
        "antigravity",
        HOME / ".gemini/antigravity/brain",
        "*/.system_generated/logs/transcript.jsonl",
    ),
    ("claude", CLAUDE / "projects", "*/*.jsonl"),
    ("cursor", HOME / ".cursor/projects", "*/agent-transcripts/**/*.jsonl"),
)


def digest(*parts):
    return hashlib.sha256(
        json.dumps(parts, ensure_ascii=False, separators=(",", ":")).encode()
    ).hexdigest()[:32]


def instant(value):
    try:
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return dt.datetime.fromtimestamp(
                value / (1000 if value > 1e11 else 1), dt.timezone.utc
            ).astimezone()
        if not isinstance(value, str) or not value:
            return None
        return dt.datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone()
    except (ValueError, OverflowError, OSError):
        return None


def local_path(raw):
    """Do not open network paths mentioned in transcripts."""
    raw = str(raw or "").strip().replace("\\", "/")
    if raw.startswith("file:///"):
        raw = unquote(raw[7:])
        if re.match(r"^/[A-Za-z]:/", raw):
            raw = raw[1:]
    if not raw or raw.startswith("//") or "\0" in raw or "://" in raw:
        return None
    return raw


def project(raw):
    """Prefer the nearest repository root. Store a basename and opaque ID only."""
    path = local_path(raw)
    if not path:
        return "unknown", "unknown", None
    path = path.rstrip("/")
    root = None
    win = bool(re.match(r"^[a-zA-Z]:/", path))
    if Path(path).is_absolute() and (os.name != "nt" or win):
        try:
            p = Path(path).resolve()
            if p.is_file():
                p = p.parent
            if p.is_dir():
                root = next((d for d in [p, *p.parents] if (d / ".git").exists()), p)
                path = root.as_posix()
        except (OSError, ValueError, RuntimeError):
            pass
    name = PurePosixPath(path).name or "unknown"
    return name, digest("project", path.casefold() if win else path), root


def inventory(root):
    names = set()
    for folder in SKILL_DIRS:
        names.update(
            p.parent.name for p in (root / folder).glob("*/SKILL.md") if p.is_file()
        )
    return names


def plugin_roots(client):
    base = {"codex": CODEX, "claude": CLAUDE}.get(client)
    if base is None:
        return []
    return sorted((base / "plugins/cache").glob("*/*/*/skills"))


def installed():
    names = inventory(HOME)
    for folder in [
        CODEX / "skills/.system",
        *plugin_roots("codex"),
        *plugin_roots("claude"),
    ]:
        names.update(p.parent.name for p in folder.glob("*/SKILL.md") if p.is_file())
    for root in (CODEX, CLAUDE):
        names.update(
            p.parent.name for p in (root / "skills").glob("*/SKILL.md") if p.is_file()
        )
    name, _, cwd = project(Path.cwd())
    if cwd and name != "unknown":
        names.update(inventory(cwd))
    return names


def identity(client, session, turn):
    return {
        "client": client,
        "session_id": digest(client, str(session)),
        "turn_id": digest(client, str(session), str(turn)),
    }


def stamp(obj):
    val = (
        obj.get("timestamp")
        or obj.get("created_at")
        or obj.get("ts")
        or obj.get("createdAt")
    )
    when = instant(val)
    return when.isoformat(timespec="seconds") if when else ""


def signature(f, offset):
    # Detect truncation, replacement and edits near the last committed line.
    f.seek(max(0, offset - 256))
    tail = f.read(min(offset, 256))
    f.seek(0)
    head = f.read(min(offset, 256))
    f.seek(offset)
    return digest(head.hex(), tail.hex())


def records(f, checkpoint, size, stats):
    # Cap peak memory for embedded media. A final incomplete line is retried later.
    limit = 8 * 1024 * 1024
    while f.tell() < size:
        pos = f.tell()
        raw = f.readline(min(limit, size - pos))
        if not raw:
            break
        if len(raw) == limit and not raw.endswith(b"\n"):
            while raw and not raw.endswith(b"\n") and f.tell() < size:
                raw = f.readline(min(limit, size - f.tell()))
            if not raw.endswith(b"\n"):
                f.seek(pos)
                break
            stats["oversize"] += 1
            checkpoint["line"] += 1
            continue
        line = checkpoint["line"]
        checkpoint["line"] += 1
        if not raw.strip():
            continue
        if raw.endswith(b"\n") and checkpoint["client"] == "codex":
            # Skip snapshots, tool outputs, reasoning, and media before JSON decoding.
            prefix = raw[:512]
            if any(
                tag in prefix
                for tag in (
                    b'"world_state"',
                    b'"token_usage_record"',
                    b'"token_count"',
                    b'"reasoning"',
                    b'"function_call_output"',
                    b'"custom_tool_call_output"',
                    b'"item_completed"',
                )
            ):
                continue
        try:
            obj = json.loads(raw)
        except (ValueError, UnicodeError, RecursionError):
            if not raw.endswith(b"\n"):
                checkpoint["line"] -= 1
                f.seek(pos)
                break
            stats["invalid"] += 1
            continue
        if isinstance(obj, dict):
            yield line, obj


def scan_file(client, file, saved, aliases, pending, stats, roots, full):
    fallback = file.parents[2].name if client == "antigravity" else file.stem
    with file.open("rb") as f:
        stat = os.fstat(f.fileno())
        info = [stat.st_size, stat.st_mtime_ns, stat.st_ino]
        if not full and saved.get("stat") == info:
            stats["unchanged"] += 1
            return saved
        offset = saved.get("offset", 0)
        if (
            full
            or not offset
            or offset >= stat.st_size
            or saved.get("signature") != signature(f, offset)
        ):
            saved = {
                "client": client,
                "line": 0,
                "state": {},
                "session": fallback,
                "project": "unknown",
                "project_id": "unknown",
            }
            f.seek(0)
        state = saved["state"]
        stats["read"] += 1
        for line, obj in records(f, saved, stat.st_size, stats):
            if client == "codex" and line == 0 and obj.get("type") == "session_meta":
                meta = obj.get("payload")
                if isinstance(meta, dict):
                    saved["session"] = str(
                        meta.get("id") or meta.get("session_id") or fallback
                    )
            elif client in ("claude", "cursor") and obj.get("sessionId"):
                saved["session"] = str(obj["sessionId"])
            try:
                skills = consume(client, obj, state, line)
            except (
                ValueError,
                AttributeError,
                TypeError,
                KeyError,
                IndexError,
                RecursionError,
            ):
                stats["invalid"] += 1
                continue
            cwd = state.pop("cwd", None)
            if cwd and isinstance(cwd, str):
                if cwd not in roots:
                    name, pid, path = project(cwd)
                    roots[cwd] = (name, pid, sorted(inventory(path)) if path else [])
                name, pid, names = roots[cwd]
                if name != "unknown":
                    saved.update(project=name, project_id=pid, installed=names)
                    known = pending.get(
                        identity(
                            client, saved["session"], state.get("turn", "initial")
                        )["turn_id"]
                    )
                    if known and known["project"] == "unknown":
                        known.update(project=name, project_id=pid)
            if not skills:
                continue
            who = identity(client, saved["session"], state.get("turn", f"L{line}"))
            turn = who["turn_id"]
            entry = pending.setdefault(
                turn,
                dict(
                    **who,
                    source=client + "_scan",
                    ts=stamp(obj),
                    project=saved["project"],
                    project_id=saved["project_id"],
                    skills=[],
                ),
            )
            if not entry["ts"]:
                entry["ts"] = stamp(obj)
            if entry["project"] == "unknown" and saved["project"] != "unknown":
                entry.update(project=saved["project"], project_id=saved["project_id"])
            for skill in skills:
                if skill not in entry["skills"]:
                    entry["skills"].append(skill)
            if client == "antigravity":
                # Link old line-based keys to the stable turn without rewriting the log.
                old = digest("ag-line", fallback, line)
                if old in aliases:
                    aliases[old] = who
        saved.update(offset=f.tell(), stat=info)
        saved["signature"] = signature(f, saved["offset"])
        saved["state"] = {
            k: v for k, v in state.items() if k in ("turn", "codex_turn", "skip_until")
        }
        return saved


def gather(cache, old_keys, full=False, clients=CLIENTS):
    saved = cache.setdefault("files", {})
    aliases = cache.setdefault("aliases", {})
    for key in old_keys:
        aliases.setdefault(key, None)
    pending, stats, roots = {}, Counter(), {}
    for client, folder, pattern in ROOTS:
        if client not in clients or not folder.is_dir():
            continue
        for file in sorted(folder.glob(pattern)):
            key = digest(client, file.as_posix())
            try:
                if not file.is_file() or not file.resolve().is_relative_to(
                    folder.resolve()
                ):
                    continue
                stats[client] += 1
                saved[key] = scan_file(
                    client,
                    file,
                    saved.get(key, {}),
                    aliases,
                    pending,
                    stats,
                    roots,
                    full,
                )
            except (OSError, RuntimeError):
                stats["unreadable"] += 1
    return list(pending.values()), dict(stats)
