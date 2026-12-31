#!/usr/bin/env python3
"""Deterministic builder and linter for progressive hands-on tutorials (v0 -> vN).

Hardcodes section structure, exact line-numbered full-file diffs, automatic
change-location line binding, optional per-version compile verification, and
anti-slop linting so tutorials never drift into overview-only guides or broken diffs.
"""

from __future__ import annotations

import argparse
import difflib
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

BANNED_GUIDE_PHRASES = (
    "开源源码导读",
    "开源代码库导读",
    "30 秒电梯简介",
    "Codebase-to-Course",
    "源码精读（已落盘不用重抄）",
)

BANNED_VAGUE_WORDS = (
    "更优雅",
    "更专业",
    "更规范",
    "最佳实践",
    "更加清晰",
    "更加优雅",
)

ELLIPSIS_IN_DIFF = re.compile(
    r"^[+\- ]\s*\d*\s*\|\s*(?://\s*\.\.\.|/\*\s*\.\.\.\s*\*/|#\s*\.\.\.|\.\.\.\s*$)"
)
CHINESE_COMMENT_IN_DIFF = re.compile(
    r"(?://|/\*|#|--).*[\u4e00-\u9fff]"
)


def load_code(entry: dict[str, Any], spec_dir: Path) -> str:
    if "code" in entry and entry["code"] is not None:
        text = str(entry["code"])
    elif "code_file" in entry and entry["code_file"]:
        p = Path(entry["code_file"])
        if not p.is_absolute():
            p = spec_dir / p
        text = p.read_text(encoding="utf-8-sig")
    else:
        raise ValueError(f"缺少 code 或 code_file: {entry.get('tag') or entry.get('label')}")
    return text.replace("\r\n", "\n").rstrip("\n") + "\n"


def full_add_diff(code: str) -> str:
    lines = code.splitlines()
    width = max(2, len(str(len(lines))))
    return "\n".join(f"+{i + 1:>{width}} | {line}" for i, line in enumerate(lines))


def full_file_diff(old_code: str, new_code: str) -> tuple[str, list[dict[str, Any]]]:
    old_lines = old_code.splitlines()
    new_lines = new_code.splitlines()
    width = max(3, len(str(len(new_lines))))
    sm = difflib.SequenceMatcher(None, old_lines, new_lines, autojunk=False)
    out: list[str] = []
    hunks: list[dict[str, Any]] = []
    new_ln = 1
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            for line in new_lines[j1:j2]:
                out.append(f" {new_ln:>{width}} | {line}")
                new_ln += 1
        elif tag == "delete":
            removed = old_lines[i1:i2]
            for line in removed:
                out.append(f"-{' ' * width} | {line}")
            hunks.append(
                {
                    "tag": "delete",
                    "start": new_ln,
                    "end": new_ln,
                    "text": "\n".join(removed),
                    "preview": [l.strip() for l in removed if l.strip()][:2],
                }
            )
        elif tag == "insert":
            added = new_lines[j1:j2]
            start = new_ln
            for line in added:
                out.append(f"+{new_ln:>{width}} | {line}")
                new_ln += 1
            hunks.append(
                {
                    "tag": "insert",
                    "start": start,
                    "end": new_ln - 1,
                    "text": "\n".join(added),
                    "preview": [l.strip() for l in added if l.strip()][:2],
                }
            )
        elif tag == "replace":
            removed = old_lines[i1:i2]
            added = new_lines[j1:j2]
            for line in removed:
                out.append(f"-{' ' * width} | {line}")
            start = new_ln
            for line in added:
                out.append(f"+{new_ln:>{width}} | {line}")
                new_ln += 1
            hunks.append(
                {
                    "tag": "replace",
                    "start": start,
                    "end": new_ln - 1,
                    "text": "\n".join(removed + added),
                    "preview": [l.strip() for l in added if l.strip()][:2],
                }
            )
    return "\n".join(out), hunks


def fmt_range(start: int, end: int) -> str:
    return f"第 {start} 行" if start == end else f"第 {start}–{end} 行"


def bind_change_notes(
    tag: str,
    hunks: list[dict[str, Any]],
    change_notes: list[dict[str, Any]],
) -> list[str]:
    if not hunks:
        raise ValueError(f"[{tag}] 与上一版源码完全相同，没有任何改动")
    if not change_notes:
        raise ValueError(f"[{tag}] 必须提供 change_notes 说明本版每一处改动")

    covered: set[int] = set()
    rendered: list[str] = []

    for idx, note in enumerate(change_notes, 1):
        desc = str(note.get("desc", "")).strip()
        if not desc:
            raise ValueError(f"[{tag}] change_notes[{idx - 1}] 缺少 desc")

        matched_indices: list[int] = []
        if "hunks" in note:
            for hi in note["hunks"]:
                if not isinstance(hi, int) or hi < 0 or hi >= len(hunks):
                    raise ValueError(f"[{tag}] change_notes[{idx - 1}] 无效的 hunk 下标: {hi}")
                matched_indices.append(hi)
        else:
            patterns = note.get("matches")
            if patterns is None:
                m = note.get("match")
                if not m:
                    raise ValueError(f"[{tag}] change_notes[{idx - 1}] 需提供 match / matches / hunks")
                patterns = [m]
            for pat in patterns:
                hits = [i for i, h in enumerate(hunks) if pat in h["text"]]
                if not hits:
                    previews = [f"#{i}({fmt_range(h['start'], h['end'])}): {h['preview']}" for i, h in enumerate(hunks)]
                    raise ValueError(
                        f"[{tag}] change_notes[{idx - 1}] 匹配串 {pat!r} 未命中任何 diff 改动块。\n"
                        f"实际改动块：\n  " + "\n  ".join(previews)
                    )
                for hi in hits:
                    if hi not in matched_indices:
                        matched_indices.append(hi)

        matched_indices.sort()
        covered.update(matched_indices)
        start = min(hunks[i]["start"] for i in matched_indices)
        end = max(hunks[i]["end"] for i in matched_indices)
        prefix = "删除 " if all(hunks[i]["tag"] == "delete" for i in matched_indices) else ""
        rendered.append(f"{idx}. **{prefix}{fmt_range(start, end)}**：{desc}")

    uncovered = [i for i in range(len(hunks)) if i not in covered]
    if uncovered:
        details = [
            f"#{i}({fmt_range(hunks[i]['start'], hunks[i]['end'])}): {hunks[i]['preview']}"
            for i in uncovered
        ]
        raise ValueError(
            f"[{tag}] 以下真实 diff 改动块未在 change_notes 中说明：\n  " + "\n  ".join(details)
        )

    return rendered


def run_compile_checks(spec: dict[str, Any], spec_dir: Path) -> None:
    cfg = spec.get("compile_check")
    if not cfg:
        return
    stage_dir = Path(cfg["stage_dir"])
    if not stage_dir.is_absolute():
        stage_dir = (spec_dir / stage_dir).resolve()
    stage_dir.mkdir(parents=True, exist_ok=True)

    staged_companions: list[Path] = []
    for comp in spec.get("companions", []):
        fname = comp.get("stage_filename") or Path(comp["target_path"]).name
        p = stage_dir / fname
        p.write_text(load_code(comp, spec_dir), encoding="utf-8")
        staged_companions.append(p)

    evo = spec["evolution"]
    target_name = cfg.get("target_filename") or Path(evo["target_path"]).name
    target_file = stage_dir / target_name
    cmd_template = cfg["command"]

    for ver in evo["versions"]:
        tag = ver["tag"]
        target_file.write_text(load_code(ver, spec_dir), encoding="utf-8")
        cmd = [
            str(arg)
            .replace("{stage_dir}", str(stage_dir))
            .replace("{target}", str(target_file))
            .replace("{tag}", str(tag))
            for arg in cmd_template
        ]
        if cfg.get("append_staged", False):
            cmd.extend(str(p) for p in staged_companions)
            cmd.append(str(target_file))
        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode != 0:
            raise RuntimeError(
                f"编译校验失败 [{tag}] (exit={res.returncode}):\n{res.stdout}\n{res.stderr}"
            )
        print(f"[compile] {tag} ({len(load_code(ver, spec_dir).splitlines())} lines) OK")


def validate_spec(spec: dict[str, Any]) -> None:
    for key in ("title", "skill_graph", "source_note", "files_to_write", "evolution", "checkpoints"):
        if not spec.get(key):
            raise ValueError(f"JSON 清单缺少必填字段: {key}")

    evo = spec["evolution"]
    if not evo.get("target_path") or not evo.get("versions"):
        raise ValueError("evolution 缺少 target_path 或 versions")
    versions = evo["versions"]
    if versions[0].get("tag") != "v0":
        raise ValueError("evolution.versions 第一版 tag 必须为 'v0'")

    for idx, ver in enumerate(versions):
        for k in ("tag", "title", "pain_title", "pain_code", "explanation", "visible_result"):
            if not ver.get(k):
                raise ValueError(f"evolution.versions[{idx}] ({ver.get('tag')}) 缺少必填字段: {k}")

    for idx, comp in enumerate(spec.get("companions", [])):
        for k in ("label", "target_path", "pain_title", "pain_code", "explanation"):
            if not comp.get(k):
                raise ValueError(f"companions[{idx}] 缺少必填字段: {k}")

    if len(spec["checkpoints"]) < 2:
        raise ValueError("checkpoints 至少包含 2 项（编译/防坑自查 + 小实验或源码思考锚点）")


def render_markdown(spec: dict[str, Any], spec_dir: Path, use_file_links: bool) -> str:
    parts: list[str] = []

    parts.append(f"# {spec['title']}")
    if spec.get("subtitle"):
        parts.append(f"\n> {spec['subtitle']}")

    parts.append("\n---\n")
    parts.append("## 一、进度与目标（15 秒定锚）\n")
    graph_title = spec.get("skill_graph_title", "当前工程技能图谱")
    parts.append(f"### {graph_title}\n")
    parts.append("```text\n" + "\n".join(spec["skill_graph"]) + "\n```\n")

    source_lines = "\n".join(f"> {line}" if line else ">" for line in spec["source_note"].splitlines())
    parts.append(
        "> [!IMPORTANT]\n"
        "> **溯源与范围声明**\n"
        f"{source_lines}\n"
        ">\n"
        "> **阅读标记约定**\n"
        "> - **✍️ 动手写**：真正写进工程的代码，每一版都先列 **「📍 本版改了哪里」**，再用 `diff` 展示**带行号的整个文件完整当前状态**（`+` 新增、`-` 删除、空格不变；敲代码时不要抄行首 `+`/`-` 和行号 `12 |`）。\n"
        "> - **🧪 示例（不用写）**：只用来展示真实 Bug 或调用方式，**不要写进项目**。\n"
    )

    parts.append("### 本步文件清单\n")
    prereqs = spec.get("prereq_files", [])
    if prereqs:
        prereq_intro = spec.get("prereq_intro", "**已就位的辅助工具（本步直接调用，不用重写）：**")
        parts.append(f"{prereq_intro}\n")
        parts.append("| 本地文件 | 一句话职责 |\n| --- | --- |")
        for item in prereqs:
            label = item["label"]
            if use_file_links and item.get("abs_path"):
                href = str(item["abs_path"]).replace("\\", "/")
                col = f"[{label}](file:///{href})"
            else:
                col = f"`{item.get('rel_path', label)}`"
            parts.append(f"| {col} | {item['desc']} |")
        parts.append("")

    write_intro = spec.get("files_to_write_intro", "**本步你亲手新建 / 改写的文件：**")
    parts.append(write_intro)
    for idx, desc in enumerate(spec["files_to_write"], 1):
        parts.append(f"{idx}. {desc}")
    parts.append("")

    section_num = 2
    companions = spec.get("companions", [])
    if companions:
        comp_heading = spec.get("companions_heading", f"先建 {len(companions)} 个配套文件")
        parts.append(f"---\n\n## 二、{comp_heading}\n")
        for comp in companions:
            code = load_code(comp, spec_dir)
            n_lines = len(code.splitlines())
            action = comp.get("action", "新建")
            pain_lang = comp.get("pain_lang", "csharp")
            parts.append(f"### {comp['label']}\n")
            if comp.get("recap"):
                recap_lines = "\n".join(f"> {l}" if l else ">" for l in comp["recap"].splitlines())
                parts.append(f"{recap_lines}\n")
            parts.append(f"#### 🧪 示例（不用写）：{comp['pain_title']}\n")
            parts.append(f"```{pain_lang}\n{comp['pain_code'].rstrip()}\n```\n")
            parts.append(comp["explanation"].strip() + "\n")
            parts.append(f"#### ✍️ 动手写：{action} `{comp['target_path']}`（第 1–{n_lines} 行全部新增）\n")
            parts.append(f"```diff\n{full_add_diff(code)}\n```\n")
            if comp.get("post_note"):
                parts.append(f"*{comp['post_note']}*\n")
            parts.append("---\n")
        section_num = 3

    cn_nums = {2: "二", 3: "三", 4: "四"}
    evo = spec["evolution"]
    versions = evo["versions"]
    tag_chain = " → ".join(v["tag"] for v in versions)
    parts.append(f"## {cn_nums[section_num]}、{evo['heading']}（`{tag_chain}`）\n")
    if evo.get("intro"):
        intro_lines = "\n".join(f"> {l}" if l else ">" for l in evo["intro"].splitlines())
        parts.append(f"{intro_lines}\n")

    prev_code: str | None = None
    prev_tag: str | None = None
    target_path = evo["target_path"]

    for idx, ver in enumerate(versions):
        tag = ver["tag"]
        code = load_code(ver, spec_dir)
        n_lines = len(code.splitlines())
        pain_lang = ver.get("pain_lang", "csharp")

        parts.append("---\n")
        parts.append(f"### {tag}：{ver['title']}\n")
        parts.append(f"#### 🧪 示例（不用写）：{ver['pain_title']}\n")
        parts.append(f"```{pain_lang}\n{ver['pain_code'].rstrip()}\n```\n")
        if ver.get("recap"):
            recap_lines = "\n".join(f"> {l}" if l else ">" for l in ver["recap"].splitlines())
            parts.append(f"{recap_lines}\n")
        parts.append(ver["explanation"].strip() + "\n")

        if prev_code is None:
            v0_action = evo.get("v0_action", "新建")
            parts.append(f"#### ✍️ 动手写：{v0_action} `{target_path}`（{tag} 完整文件，共 {n_lines} 行）\n")
            parts.append(f"```diff\n{full_add_diff(code)}\n```\n")
        else:
            diff_text, hunks = full_file_diff(prev_code, code)
            notes = bind_change_notes(tag, hunks, ver.get("change_notes", []))
            parts.append(f"> **📍 本版改了哪里（对照 {prev_tag}）**")
            for item in notes:
                parts.append(f"> {item}")
            parts.append("")
            is_last = idx == len(versions) - 1
            suffix = f"最终完整成品，共 {n_lines} 行" if is_last else f"完整文件当前状态，共 {n_lines} 行"
            parts.append(f"#### ✍️ 动手写：升级 `{target_path}` 到 {tag}（{suffix}）\n")
            parts.append(f"```diff\n{diff_text}\n```\n")

        parts.append(f"✅ **{tag} 可见结果**：{ver['visible_result']}\n")
        prev_code = code
        prev_tag = tag

    section_num += 1
    parts.append(f"---\n\n## {cn_nums[section_num]}、项目实战检验点（以战代考）\n")
    if spec.get("checkpoints_intro"):
        parts.append(spec["checkpoints_intro"].strip() + "\n")
    for cp in spec["checkpoints"]:
        parts.append(cp.strip())
    parts.append("")
    if spec.get("next_step_note"):
        parts.append(f"*（{spec['next_step_note']}）*\n")

    return "\n".join(parts).rstrip() + "\n"


def lint_markdown(text: str) -> list[str]:
    errors: list[str] = []
    for phrase in BANNED_GUIDE_PHRASES:
        if phrase in text:
            errors.append(f"禁用导读体例用语：{phrase}")

    required_markers = (
        "## 一、进度与目标",
        "🧪 示例（不用写）",
        "✍️ 动手写",
        "📍 本版改了哪里",
        "可见结果",
        "项目实战检验点",
    )
    for marker in required_markers:
        if marker not in text:
            errors.append(f"缺少必填结构标记：{marker}")

    # Check prose (outside fenced code blocks) for vague buzzwords
    # and enforce Chinese teaching comments on added code inside diff blocks.
    in_fence = False
    fence_lang = ""
    diff_start_line = 0
    diff_added_code = 0
    diff_chinese_comments = 0
    for ln_no, line in enumerate(text.splitlines(), 1):
        stripped = line.strip()
        if stripped.startswith("```"):
            if not in_fence:
                in_fence = True
                fence_lang = stripped[3:].strip().lower()
                if fence_lang == "diff":
                    diff_start_line = ln_no
                    diff_added_code = 0
                    diff_chinese_comments = 0
            else:
                if fence_lang == "diff" and diff_added_code >= 3 and diff_chinese_comments == 0:
                    errors.append(
                        f"第 {diff_start_line} 行 diff 代码块缺少中文教学注释：请在关键方法、公式或分支旁补充中文说明"
                    )
                in_fence = False
                fence_lang = ""
            continue
        if in_fence:
            if fence_lang == "diff":
                if ELLIPSIS_IN_DIFF.match(line):
                    errors.append(f"第 {ln_no} 行 diff 代码块内禁止使用省略号占位：{stripped}")
                if line.startswith("+"):
                    body = line.split("|", 1)[1].strip() if "|" in line else line[1:].strip()
                    if body:
                        diff_added_code += 1
                        if CHINESE_COMMENT_IN_DIFF.search(body):
                            diff_chinese_comments += 1
        else:
            for word in BANNED_VAGUE_WORDS:
                if word in line:
                    errors.append(f"第 {ln_no} 行出现空泛虚词「{word}」，请改写为具体故障或性能后果")

    if "{{" in text or "}}" in text:
        errors.append("正文包含未转义双花括号 {{ 或 }}")

    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec", nargs="?", type=Path, help="教程 JSON 清单路径")
    parser.add_argument("--out", type=Path, help="输出给工程 Docs/ 的 Markdown 路径")
    parser.add_argument("--artifact", type=Path, help="可选：输出带 file:/// 链接的预览副本路径")
    parser.add_argument("--skip-compile", action="store_true", help="跳过 compile_check（仅用于调试排版）")
    parser.add_argument("--lint", type=Path, help="单独对已有 Markdown 执行硬规则校验")
    args = parser.parse_args()

    if args.lint:
        content = args.lint.read_text(encoding="utf-8-sig")
        errs = lint_markdown(content)
        if errs:
            for e in errs:
                print(f"[LINT ERROR] {e}", file=sys.stderr)
            return 1
        print(f"[LINT OK] {args.lint}")
        return 0

    if not args.spec:
        parser.error("请提供 spec.json 路径，或使用 --lint <file.md>")

    spec_path = args.spec.resolve()
    spec = json.loads(spec_path.read_text(encoding="utf-8-sig"))
    validate_spec(spec)

    if not args.skip_compile:
        run_compile_checks(spec, spec_path.parent)

    docs_md = render_markdown(spec, spec_path.parent, use_file_links=False)
    errs = lint_markdown(docs_md)
    if errs:
        for e in errs:
            print(f"[LINT ERROR] {e}", file=sys.stderr)
        return 1

    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(docs_md, encoding="utf-8")
        print(f"[WRITE] {args.out} ({len(docs_md.splitlines())} lines)")

    if args.artifact:
        art_md = render_markdown(spec, spec_path.parent, use_file_links=True)
        art_errs = lint_markdown(art_md)
        if art_errs:
            for e in art_errs:
                print(f"[ARTIFACT LINT ERROR] {e}", file=sys.stderr)
            return 1
        args.artifact.parent.mkdir(parents=True, exist_ok=True)
        args.artifact.write_text(art_md, encoding="utf-8")
        print(f"[WRITE] {args.artifact} ({len(art_md.splitlines())} lines)")

    if not args.out and not args.artifact:
        print(f"[CHECK OK] {spec_path.name} ({len(docs_md.splitlines())} lines)")

    return 0


if __name__ == "__main__":
    sys.exit(main())
