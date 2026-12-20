#!/usr/bin/env python3
"""
个人私有 Skill 调用频率统计器（零第三方依赖，数据绝不写入任何 Git 项目仓库）

默认私有数据路径：
    ~/.gemini/config/local-stats/skill-usage.jsonl

特性：
    1. 自动排除统计器/策展器自身（默认排除 skill-curator-cn、skill-usage-stats），仅统计其他技能的真实使用频次。
    2. 支持跨项目手动/自动记录 (`log`) 与自动扫描本机 Antigravity 对话记录 (`scan`) 双模式。
    3. 支持按全局/指定项目/近 N 天输出排行榜与“零使用吃灰技能”清单 (`report`)。

用法示例：
    python skill_usage_stats.py log --project jinengdasai --skills research-cn,godot-scene-art-cn
    python skill_usage_stats.py scan
    python skill_usage_stats.py report
    python skill_usage_stats.py report --project jinengdasai --days 30
"""

from __future__ import annotations

import argparse
import collections
import datetime as dt
import json
import pathlib
import re
import sys
from typing import Any

HOME = pathlib.Path.home()
STATS_DIR = HOME / ".gemini" / "config" / "local-stats"
DEFAULT_LOG = STATS_DIR / "skill-usage.jsonl"
INSTALLED_SKILLS_DIR = HOME / ".gemini" / "config" / "skills"
BRAIN_DIR = HOME / ".gemini" / "antigravity" / "brain"

# 默认排除统计功能/策展自身，保证只统计“自身以外”的技能使用频率
DEFAULT_EXCLUDED = {
    "skill-curator-cn",
    "skill-usage-stats",
    "skill-tracker",
}

SKILL_LINE_RE = re.compile(r"📌\s*本轮使用\s*Skill[：:]\s*([^\n\r]+)")
SKILL_NAME_RE = re.compile(r"([a-zA-Z0-9][a-zA-Z0-9_-]{1,60})")


def ensure_stats_dir(log_path: pathlib.Path) -> None:
    log_path.parent.mkdir(parents=True, exist_ok=True)


def parse_skill_list(raw: str, excluded: set[str]) -> list[str]:
    cleaned = raw.strip()
    if not cleaned or cleaned in ("无", "none", "None", "-"):
        return []
    result: list[str] = []
    # 支持中文顿号、逗号、英文逗号分隔，剥离括号内的用途说明
    for part in re.split(r"[、,，;；]+", cleaned):
        part = re.sub(r"[（(].*?[）)]", "", part).strip()
        m = SKILL_NAME_RE.match(part)
        if not m:
            continue
        name = m.group(1).strip()
        if name.lower() in ("none", "null") or name in excluded:
            continue
        if name not in result:
            result.append(name)
    return result


def load_records(log_path: pathlib.Path) -> list[dict[str, Any]]:
    if not log_path.exists():
        return []
    records: list[dict[str, Any]] = []
    for line in log_path.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            records.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return records


def cmd_log(args: argparse.Namespace) -> int:
    log_path = pathlib.Path(args.log_file)
    excluded = set(DEFAULT_EXCLUDED)
    if args.exclude:
        excluded.update(x.strip() for x in args.exclude.split(",") if x.strip())

    skills = parse_skill_list(args.skills, excluded)
    if not skills:
        print("未记录：有效技能列表为空（或全部被自身排除规则过滤）。")
        return 0

    ensure_stats_dir(log_path)
    project_name = pathlib.Path(args.project).name if ("/" in args.project or "\\" in args.project) else args.project
    entry = {
        "ts": dt.datetime.now().isoformat(timespec="seconds"),
        "source": "manual_log",
        "project": project_name or "unknown",
        "skills": skills,
        "note": args.note or "",
    }
    with log_path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    print(f"OK logged ({project_name}): {', '.join(skills)} -> {log_path}")
    return 0


def iter_strings(obj: Any):
    if isinstance(obj, str):
        yield obj
    elif isinstance(obj, dict):
        for v in obj.values():
            yield from iter_strings(v)
    elif isinstance(obj, list):
        for item in obj:
            yield from iter_strings(item)


def cmd_scan(args: argparse.Namespace) -> int:
    """扫描本机 Antigravity 历史 transcript.jsonl 中的 `📌 本轮使用 Skill：` 标注并去重入库。"""
    log_path = pathlib.Path(args.log_file)
    excluded = set(DEFAULT_EXCLUDED)
    if args.exclude:
        excluded.update(x.strip() for x in args.exclude.split(",") if x.strip())

    if not BRAIN_DIR.exists():
        print(f"未找到本机对话日志目录: {BRAIN_DIR}")
        return 0

    installed_set = set(get_installed_skills(excluded))
    existing = load_records(log_path)
    seen_keys = {r.get("dedup_key") for r in existing if r.get("dedup_key")}

    added = 0
    ensure_stats_dir(log_path)
    with log_path.open("a", encoding="utf-8") as out:
        for conv_dir in sorted(BRAIN_DIR.iterdir()):
            tfile = conv_dir / ".system_generated" / "logs" / "transcript.jsonl"
            if not tfile.is_file():
                continue
            conv_id = conv_dir.name
            project_guess = "unknown"
            try:
                lines = tfile.read_text(encoding="utf-8", errors="ignore").splitlines()
            except OSError:
                continue

            for idx, raw_line in enumerate(lines):
                try:
                    obj = json.loads(raw_line)
                except json.JSONDecodeError:
                    continue

                # 从真实反序列化文本中识别项目名（过滤 dev/工具目录）
                if project_guess == "unknown":
                    for s in iter_strings(obj):
                        pm = re.search(r"\b[dDeEfF]:[\\/]([A-Za-z0-9_.-]{2,40})[\\/]", s)
                        if pm:
                            cand = pm.group(1)
                            if cand.lower() not in ("dev", "users", "windows", "program", "godot_v4.7.2-stable_mono_win64"):
                                project_guess = cand
                                break

                if "本轮使用" not in raw_line:
                    continue

                for text in iter_strings(obj):
                    if "📌" not in text or "本轮使用" not in text:
                        continue
                    # 跳过规则定义与提示文本本身
                    if "<skill-name-1>" in text or "严禁虚报未实际读取" in text:
                        continue
                    for m in SKILL_LINE_RE.finditer(text):
                        raw_val = m.group(1).strip()
                        skills = parse_skill_list(raw_val, excluded)
                        # 仅保留已安装技能或带连字符的标准技能名，防止误抓自然语言单词
                        skills = [s for s in skills if (s in installed_set or "-" in s)]
                        if not skills:
                            continue
                        dedup_key = f"antigravity:{conv_id}:L{idx}:{','.join(skills)}"
                        if dedup_key in seen_keys:
                            continue
                        seen_keys.add(dedup_key)
                        ts_val = obj.get("timestamp") or dt.datetime.fromtimestamp(tfile.stat().st_mtime).isoformat(timespec="seconds")
                        entry = {
                            "ts": str(ts_val)[:19],
                            "source": "antigravity_scan",
                            "project": project_guess,
                            "skills": skills,
                            "dedup_key": dedup_key,
                        }
                        out.write(json.dumps(entry, ensure_ascii=False) + "\n")
                        added += 1

    print(f"OK scan complete: 新增 {added} 条历史技能调用记录 -> {log_path}")
    return 0


def get_installed_skills(excluded: set[str]) -> list[str]:
    if not INSTALLED_SKILLS_DIR.exists():
        return []
    names = []
    for p in sorted(INSTALLED_SKILLS_DIR.iterdir()):
        if p.is_dir() and (p / "SKILL.md").is_file() and p.name not in excluded:
            names.append(p.name)
    return names


def make_bar(val: int, max_val: int, width: int = 18) -> str:
    if max_val <= 0:
        return "░" * width
    n = max(1, round(val / max_val * width)) if val > 0 else 0
    return "█" * n + "░" * (width - n)


def cmd_report(args: argparse.Namespace) -> int:
    log_path = pathlib.Path(args.log_file)
    excluded = set(DEFAULT_EXCLUDED)
    if args.exclude:
        excluded.update(x.strip() for x in args.exclude.split(",") if x.strip())

    records = load_records(log_path)
    cutoff = None
    if args.days and args.days > 0:
        cutoff = dt.datetime.now() - dt.timedelta(days=args.days)

    skill_counts: collections.Counter[str] = collections.Counter()
    skill_last: dict[str, str] = {}
    project_counts: collections.Counter[str] = collections.Counter()
    project_skills: dict[str, collections.Counter[str]] = collections.defaultdict(collections.Counter)

    total_events = 0
    for r in records:
        proj = str(r.get("project", "unknown"))
        if args.project and args.project.lower() not in proj.lower():
            continue
        ts_str = str(r.get("ts", ""))
        if cutoff and ts_str:
            try:
                ts_dt = dt.datetime.fromisoformat(ts_str[:19])
                if ts_dt < cutoff:
                    continue
            except ValueError:
                pass
        valid_skills = [s for s in r.get("skills", []) if s not in excluded]
        if not valid_skills:
            continue
        total_events += 1
        project_counts[proj] += 1
        for s in valid_skills:
            skill_counts[s] += 1
            project_skills[proj][s] += 1
            if ts_str > skill_last.get(s, ""):
                skill_last[s] = ts_str[:10]

    print("============================================================")
    print("  个人 Skill 使用频率统计（已自动排除统计/策展自身）")
    print(f"  私有数据文件: {log_path}")
    if args.project:
        print(f"  项目过滤: {args.project}")
    if args.days:
        print(f"  统计窗口: 最近 {args.days} 天")
    print(f"  有效调用轮次: {total_events} ｜ 总技能触发次: {sum(skill_counts.values())}")
    print("============================================================")

    if not skill_counts:
        print("\n暂无有效调用记录。可先运行 `python skill_usage_stats.py scan` 扫描本机历史日志。")
    else:
        max_c = skill_counts.most_common(1)[0][1]
        total_c = sum(skill_counts.values())
        print("\n[全局技能使用排行]")
        for name, cnt in skill_counts.most_common():
            pct = cnt / total_c * 100.0
            bar = make_bar(cnt, max_c)
            last_d = skill_last.get(name, "-")
            print(f"  {name:<24} {bar} {cnt:>3} 次 ({pct:>5.1f}%)  最近: {last_d}")

        print("\n[按项目分布]")
        for proj, pcnt in project_counts.most_common():
            top_str = ", ".join(f"{k}×{v}" for k, v in project_skills[proj].most_common(4))
            print(f"  - {proj}（{pcnt} 轮）：{top_str}")

    installed = get_installed_skills(excluded)
    unused = [s for s in installed if skill_counts.get(s, 0) == 0]
    if installed:
        print(f"\n[已安装但当前窗口 0 使用（共 {len(unused)}/{len(installed)} 个，可作为瘦身参考）]")
        print("  " + ("、".join(unused) if unused else "无（全部已安装技能均被实际调用过！）"))
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="个人私有 Skill 使用频率统计器（数据仅存本机，不入 Git 仓库）")
    p.add_argument("--log-file", default=str(DEFAULT_LOG), help="私有 JSONL 统计文件路径")
    p.add_argument("--exclude", default="", help="额外排除的技能名（逗号分隔）")
    sub = p.add_subparsers(dest="cmd", required=True)

    p_log = sub.add_parser("log", help="追加一条项目技能使用记录")
    p_log.add_argument("--project", required=True, help="当前项目名或路径")
    p_log.add_argument("--skills", required=True, help="本轮使用的技能列表（逗号或顿号分隔）")
    p_log.add_argument("--note", default="", help="可选简短备注")
    p_log.set_defaults(func=cmd_log)

    p_scan = sub.add_parser("scan", help="自动扫描本机 Antigravity 历史对话日志补充统计")
    p_scan.set_defaults(func=cmd_scan)

    p_rep = sub.add_parser("report", help="输出技能使用频率排行榜与吃灰技能清单")
    p_rep.add_argument("--project", default="", help="按项目名模糊筛选")
    p_rep.add_argument("--days", type=int, default=0, help="仅统计最近 N 天（0 表示全部）")
    p_rep.set_defaults(func=cmd_report)
    return p


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
