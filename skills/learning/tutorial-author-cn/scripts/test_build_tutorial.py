#!/usr/bin/env python3
"""Unit tests for build_tutorial.py."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent / "build_tutorial.py"


def sample_spec() -> dict:
    return {
        "title": "Step 1.0 实战开发指南：示例计数器",
        "subtitle": "测试用清单",
        "skill_graph": ["[🎯 当前实战] Step 1.0 计数器"],
        "source_note": "示例溯源声明",
        "files_to_write": ["新建 `Counter.cs`（v0 → v1）"],
        "evolution": {
            "heading": "`Counter.cs` 渐进演进",
            "target_path": "Assets/Counter.cs",
            "versions": [
                {
                    "tag": "v0",
                    "title": "最简骨架",
                    "pain_title": "直接暴露字段被外部改坏",
                    "pain_code": "counter.Value = -999;",
                    "explanation": "先封装私有字段与递增方法。",
                    "code": (
                        "// 计数器核心类\n"
                        "public class Counter\n"
                        "{\n"
                        "    private int _v;\n"
                        "    // 递增计数值\n"
                        "    public void Inc() => _v++;\n"
                        "}\n"
                    ),
                    "visible_result": "编译 0 Error。",
                },
                {
                    "tag": "v1",
                    "title": "增加只读属性与重置方法",
                    "pain_title": "外部读不到当前值且无法归零",
                    "pain_code": "var n = counter._v; // 编译报错",
                    "explanation": "新增只读属性 `Value` 与 `Reset()`。",
                    "change_notes": [
                        {"match": "public int Value", "desc": "暴露只读属性与归零方法"}
                    ],
                    "code": (
                        "// 计数器核心类\n"
                        "public class Counter\n"
                        "{\n"
                        "    private int _v;\n"
                        "    // 只读暴露当前计数\n"
                        "    public int Value => _v;\n"
                        "    // 递增计数值\n"
                        "    public void Inc() => _v++;\n"
                        "    // 归零重置计数器\n"
                        "    public void Reset() => _v = 0;\n"
                        "}\n"
                    ),
                    "visible_result": "编译 0 Error，外部可读 Value 并 Reset。",
                },
            ],
        },
        "checkpoints": [
            "1. 确认 `Counter.cs` 编译 0 Error。",
            "2. 把 `Reset()` 改成设为 1，观察结果。",
        ],
    }


class BuildTutorialTests(unittest.TestCase):
    def test_build_success_and_exact_line_numbers(self) -> None:
        spec = sample_spec()
        spec["evolution"]["versions"][1]["change_notes"] = [
            {"match": "public int Value", "desc": "暴露只读属性"},
            {"match": "public void Reset", "desc": "新增归零方法"},
        ]
        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            sp = tdir / "spec.json"
            out = tdir / "out.md"
            sp.write_text(json.dumps(spec, ensure_ascii=False), encoding="utf-8")
            res = subprocess.run(
                [sys.executable, str(SCRIPT), str(sp), "--out", str(out)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
            md = out.read_text(encoding="utf-8")
            self.assertIn("**第 5–6 行**：暴露只读属性", md)
            self.assertIn("**第 9–10 行**：新增归零方法", md)
            self.assertIn("+  6 |     public int Value => _v;", md)

    def test_uncovered_hunk_fails(self) -> None:
        spec = sample_spec()
        # Only covers Value, leaves Reset uncovered -> must fail!
        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            sp = tdir / "spec.json"
            sp.write_text(json.dumps(spec, ensure_ascii=False), encoding="utf-8")
            res = subprocess.run(
                [sys.executable, str(SCRIPT), str(sp)],
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(res.returncode, 0)
            self.assertIn("未在 change_notes 中说明", res.stderr)

    def test_vague_word_and_guide_phrase_rejected_by_lint(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            md = Path(tmp) / "bad.md"
            md.write_text(
                "# Step 1.1 开源源码导读\n\n这样写更优雅。\n```diff\n+ 1 | // ...\n```\n",
                encoding="utf-8",
            )
            res = subprocess.run(
                [sys.executable, str(SCRIPT), "--lint", str(md)],
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(res.returncode, 0)
            self.assertIn("禁用导读体例用语", res.stderr)
            self.assertIn("空泛虚词", res.stderr)
            self.assertIn("禁止使用省略号占位", res.stderr)

    def test_missing_chinese_comment_rejected_by_lint(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            md = Path(tmp) / "bare.md"
            md.write_text(
                "# 示例\n\n## 一、进度与目标\n\n"
                "🧪 示例（不用写）\n\n📍 本版改了哪里\n\n"
                "✍️ 动手写\n\n```diff\n"
                "+1 | // English only comment\n"
                "+2 | public class Demo\n"
                "+3 | {\n"
                "+4 |     public int X => 1;\n"
                "+5 | }\n"
                "```\n\n可见结果\n\n项目实战检验点\n",
                encoding="utf-8",
            )
            res = subprocess.run(
                [sys.executable, str(SCRIPT), "--lint", str(md)],
                capture_output=True,
                text=True,
            )
            self.assertNotEqual(res.returncode, 0)
            self.assertIn("缺少中文教学注释", res.stderr)


if __name__ == "__main__":
    unittest.main()
