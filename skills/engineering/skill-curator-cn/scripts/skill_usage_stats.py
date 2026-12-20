#!/usr/bin/env python3
"""Private skill usage ledger. Requires Python 3.10+, no external services."""

from __future__ import annotations

import argparse
import collections
import contextlib
import datetime as dt
import json
import os
import re
import sys
import tempfile
import uuid
from pathlib import Path

from usage_events import parse_skills
from usage_sources import (
    CLIENTS,
    DEFAULT_LOG,
    digest,
    gather,
    identity,
    installed,
    instant,
    project,
)


def private_path(path):
    """Never put a log, checkpoint, lock or export into a working tree."""
    path = path.expanduser()
    if path.is_symlink() or (path.is_file() and path.stat().st_nlink > 1):
        raise ValueError("请使用独立的本地统计文件，不支持链接")
    path = path.resolve()
    if any(
        d.name.lower() == ".git"
        or (d / ".git").exists()
        or ((d / "HEAD").is_file() and (d / "objects").is_dir())
        for d in path.parents
    ):
        raise ValueError("统计文件不能位于 Git 仓库内")
    return path


@contextlib.contextmanager
def exclusive(log):
    target = private_path(log.with_suffix(".lock"))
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
    path.parent.mkdir(exist_ok=True, parents=True, mode=0o700)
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


def legacy_key(row):
    m = re.fullmatch(r"antigravity:(.+):L(\d+):.*", str(row.get("dedup_key", "")))
    return digest("ag-line", m[1], int(m[2])) if m else None


def read_log(path):
    rows = []
    errors = 0
    if path.exists():
        with path.open("rb") as f:
            for line in f:
                try:
                    row = json.loads(line)
                except (ValueError, UnicodeError, RecursionError):
                    errors += 1
                    continue
                if not isinstance(row, dict) or not isinstance(row.get("skills"), list):
                    errors += 1
                    continue
                rows.append(row)
    return rows, errors


def cache_for(path):
    try:
        obj = json.loads(path.read_bytes())
        if (
            isinstance(obj, dict)
            and obj.get("version") == 2
            and isinstance(obj.get("files"), dict)
        ):
            return obj
    except (FileNotFoundError, ValueError, UnicodeError):
        pass
    return {"version": 2, "files": {}, "aliases": {}}


def merge(rows, cache):
    # Keep older raw lines intact. New records are per-turn increments.
    result = {}
    for i, row in enumerate(rows):
        alias = cache.get("aliases", {}).get(legacy_key(row)) or {}
        client = row.get("client") or (
            "antigravity" if row.get("source") == "antigravity_scan" else "manual"
        )
        uid = (
            alias.get("turn_id")
            or row.get("turn_id")
            or row.get("dedup_key")
            or f"old-{i}"
        )
        if not isinstance(uid, str) or not isinstance(client, str):
            continue
        stamp = instant(row.get("ts"))
        item = result.setdefault(
            uid,
            {
                "ts": stamp.isoformat(timespec="seconds") if stamp else "",
                "client": client,
                "skills": [],
                "project": str(row.get("project") or "unknown"),
                "project_id": str(row.get("project_id") or ""),
            },
        )
        if item["project"] == "unknown" and row.get("project"):
            item.update(
                project=str(row["project"]), project_id=str(row.get("project_id") or "")
            )
        if not item["ts"] and stamp:
            item["ts"] = stamp.isoformat(timespec="seconds")
        for name in row["skills"]:
            for bounded in parse_skills(name):
                if bounded not in item["skills"]:
                    item["skills"].append(bounded)
    return result


def append_new(log, rows, cache, entries):
    seen = merge(rows, cache)
    new = []
    for row in entries:
        previous = seen.get(row["turn_id"], {}).get("skills", [])
        extra = [s for s in row["skills"] if s not in previous]
        if extra:
            new.append({**row, "skills": extra})
    if new:
        log.parent.mkdir(exist_ok=True, parents=True, mode=0o700)
        with log.open("a+b") as f:
            if f.tell():
                f.seek(-1, 2)
                if f.read(1) != b"\n":
                    f.write(b"\n")
            for record in new:
                f.write((json.dumps(record, ensure_ascii=False) + "\n").encode())
            f.flush()
            os.fsync(f.fileno())
        rows.extend(new)
    return len(new)


def snapshot(rows, cache, args):
    now = dt.datetime.now().astimezone()
    events = []
    exclude = {s.strip().casefold() for s in args.exclude.split(",") if s.strip()}
    days = getattr(args, "days", 0)
    if days < 0:
        raise ValueError("天数不能为负数")
    target = getattr(args, "project", "")
    client = getattr(args, "client", None)
    groups = collections.defaultdict(set)
    merged = merge(rows, cache)
    for e in merged.values():
        if e["project_id"]:
            groups[e["project"].casefold()].add(e["project_id"])
    for e in merged.values():
        if client and e["client"] != client:
            continue
        name = e["project"]
        if e["project_id"] and len(groups[name.casefold()]) > 1:
            e["project"] += f" · {e['project_id'][:8]}"
        if target and target.casefold() not in (
            name.casefold(),
            e["project"].casefold(),
            e["project_id"],
        ):
            continue
        when = instant(e["ts"])
        if days and (not when or not 0 <= (now.date() - when.date()).days < days):
            continue
        e["skills"] = [s for s in e["skills"] if s.casefold() not in exclude]
        if e["skills"]:
            events.append(e)
    names = installed()
    for checkpoint in cache.get("files", {}).values():
        names.update(checkpoint.get("installed", []))
    names = sorted(
        s for s in names if parse_skills(s) == [s] and s.casefold() not in exclude
    )
    return {
        "generated_at": now.isoformat(timespec="seconds"),
        "events": events,
        "installed": names,
    }


def report(data):
    frequency = collections.Counter()
    projects = collections.Counter()
    last = {}
    for event in data["events"]:
        projects[event["project"]] += 1
        frequency.update(event["skills"])
        for name in event["skills"]:
            last[name] = max(last.get(name, ""), event["ts"][:10])
    print(f"有效调用轮次 {len(data['events'])}　技能触发 {sum(frequency.values())} 次")
    for name, n in frequency.most_common():
        print(f"  {name:<30} {n:5d} 次　最近 {last[name] or '未知'}")
    for name, n in projects.most_common():
        print(f"  {name}　{n} 轮")
    unused = set(data["installed"]) - frequency.keys()
    print(f"当前范围无记录 {len(unused)} 个　" + "、".join(sorted(unused)))


def dashboard(log, data):
    path = log.with_suffix(".html")
    template = (
        Path(__file__).with_name("usage_dashboard.html").read_text(encoding="utf8")
    )
    if template.count("__USAGE_DATA__") != 1:
        raise ValueError("看板模板损坏")
    payload = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
    atomic(path, template.replace("__USAGE_DATA__", payload))
    print(f"离线看板 {path}")


def handle(args):
    log = private_path(args.log_file)
    if log.suffix.lower() != ".jsonl":
        raise ValueError("请使用 .jsonl 统计文件")
    path = private_path(log.with_suffix(".state.json"))
    cache = cache_for(path)
    rows, errors = read_log(log)
    if errors:
        print(f"已跳过 {errors} 条损坏记录，原文件保留", file=sys.stderr)
    excluded = {s.strip().casefold() for s in args.exclude.split(",")}
    if args.cmd == "log":
        if bool(args.session) != bool(args.turn):
            raise ValueError("--session 和 --turn 必须同时指定")
        names = [s for s in parse_skills(args.skills) if s.casefold() not in excluded]
        name, pid, _ = project(args.project)
        record = {
            **identity(
                args.client, args.session or uuid.uuid4().hex, args.turn or "manual"
            ),
            "ts": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
            "source": "manual_log",
            "project": name,
            "project_id": pid,
            "skills": names,
        }
        print("新增记录", append_new(log, rows, cache, [record]))
        return
    if args.cmd in ("scan", "sync"):
        # An absent/truncated log must not inherit the previous read cursor.
        size = log.stat().st_size if log.exists() else 0
        if size < cache.get("log_size", 0):
            cache = {"version": 2, "files": {}, "aliases": {}}
        old = {key for row in rows if (key := legacy_key(row))}
        entries, stats = gather(cache, old, args.full, args.clients or CLIENTS)
        for entry in entries:
            entry["skills"] = [
                s for s in entry["skills"] if s.casefold() not in excluded
            ]
        count = append_new(log, rows, cache, entries)
        cache["log_size"] = log.stat().st_size if log.exists() else 0
        cache["last_sync"] = (
            dt.datetime.now().astimezone().isoformat(timespec="seconds")
        )
        cache["last_status"] = stats
        atomic(path, json.dumps(cache, ensure_ascii=False))
        print("新增记录", count, "扫描摘要", stats)
        if args.cmd == "scan":
            return
    data = snapshot(rows, cache, args)
    if args.cmd == "report":
        if args.json:
            print(json.dumps(data, ensure_ascii=False))
        else:
            report(data)
    else:
        dashboard(log, data)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--log-file", type=Path, default=DEFAULT_LOG)
    p.add_argument("--exclude", default="", help="排除的技能名，用英文逗号分隔")
    cmds = p.add_subparsers(dest="cmd", required=True)
    for name in ("sync", "scan"):
        c = cmds.add_parser(
            name, help="增量扫描" + ("并更新看板" if name == "sync" else "")
        )
        c.add_argument("--full", action="store_true", help="重新核对全部日志，按轮去重")
        c.add_argument("--client", choices=CLIENTS, action="append", dest="clients")
    cmds.add_parser("dashboard", help="仅根据本地统计生成离线看板")
    c = cmds.add_parser("report")
    c.add_argument("--json", action="store_true")
    c.add_argument("--days", type=int, default=0)
    c.add_argument("--project", default="")
    c.add_argument("--client", choices=(*CLIENTS, "manual"))
    c = cmds.add_parser("log")
    c.add_argument("--skills", required=True)
    c.add_argument("--project", required=True)
    c.add_argument("--client", choices=(*CLIENTS, "manual"), default="manual")
    c.add_argument("--session")
    c.add_argument("--turn")
    c.add_argument("--note", help="兼容旧命令，备注不再存储")
    args = p.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    if os.name == "posix":
        os.umask(0o077)
    try:
        lock = (
            exclusive(private_path(args.log_file))
            if args.cmd != "report"
            else contextlib.nullcontext()
        )
        with lock:
            handle(args)
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"未完成统计　{exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
