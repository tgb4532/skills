"""Exercise the actual CLI with two synthetic projects and an isolated home."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest


TOOL = Path(__file__).with_name("memory.py").resolve()
WRITING = TOOL.parents[1] / "references" / "MEMORY-WRITING.md"
TEMPLATE = WRITING.with_name("MEMORY-TEMPLATE.md")
NOTE = """# i get it

## 我理解的用户
### 沟通偏好
短句，先给结论。
### 工作方式
### 判断与审美标准
### 用户纠正与经验

## 我们要做的事
### 长期任务树
- ◐ 初赛接通第一幕。
### 重要决策与原因
### 尚未达成共识的想法

## 我们做到哪里了
### 当前进展
### 遇到的困难
### 下一步
仅在本机验证，下一步确认存档。
"""
TREE = """### 任务树
- 序章
  - 操作教学
    - 走路已验收
  - 夜景
    - 待验收
- 第二章
  - 夜景
    - 待验收
"""


class ProjectMemoryTests(unittest.TestCase):
    tool = TOOL

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        home = str(self.root / "用户")
        self.env = dict(os.environ, HOME=home, USERPROFILE=home)
        self.a, self.b = [self.root / v / "同名项目" for v in ("one", "two")]
        for d in (self.a, self.b):
            (d / ".git").mkdir(parents=True)
            (d / "src").mkdir()

    def cli(self, *args, body="", root=None, ok=True):
        r = subprocess.run([sys.executable, "-I", "-B", "-X", "utf8", str(self.tool), *args],
                           input=body, cwd=root or self.a, env=self.env,
                           encoding="utf8", capture_output=True, timeout=15)
        self.assertEqual(r.returncode == 0, ok, r.stderr)
        return r.stdout

    def event(self, client="codex", **kwargs):
        packet = {"cwd": str(self.a)}
        if client == "codex":
            packet.update(hook_event_name="SessionStart", source="startup")
        else:
            packet.update(hookEventName="SessionStart", workspacePaths=[str(self.a)])
        packet.update(kwargs)
        return json.loads(self.cli("hook", client, body=json.dumps(packet)))

    def show(self, root=None):
        name, version, *lines = self.cli("show", root=root).splitlines()
        path = Path(name)
        self.assertTrue(path.is_relative_to(self.root / "用户"))
        return path, version, "\n".join(lines).strip()

    def test_isolation_and_no_preset(self):
        path, v, text = self.show()
        self.assertEqual(text, "")
        self.assertFalse(path.exists())
        self.assertEqual(self.show(self.a / "src")[0], path)
        self.assertNotEqual(self.show(self.b)[0], path)
        self.cli("put", v, body=NOTE, root=self.b, ok=False)
        self.cli("put", v, body=NOTE)
        self.assertEqual(self.show(self.a / "src")[2], NOTE.strip())
        self.assertEqual(self.show(self.b)[2], "")
        self.assertFalse(any(self.a.rglob("memory.md")))

    def test_concurrent_changes_and_noop(self):
        path, v, _ = self.show()
        self.cli("put", v, body=NOTE)
        self.cli("put", v, body=NOTE + "旧快照", ok=False)
        stamp = path.stat().st_mtime_ns
        _, v2, _ = self.show()
        self.cli("put", v2, body=NOTE)
        self.assertEqual(path.stat().st_mtime_ns, stamp)
        self.cli("put", v2, body="一行内容", ok=False)
        path.with_suffix(".lock").touch()
        self.cli("put", v2, body=NOTE+"另一项", ok=False)
        self.assertEqual(self.show()[2], NOTE.strip())

    def test_no_automatic_length_limit(self):
        long = NOTE + "后来确认的不同阶段。\n" * 650 + "最后的条件"
        self.cli("put", self.show()[1], body=long)
        self.assertEqual(self.show()[2], long)
        self.assertIn("最后的条件", self.event()["hookSpecificOutput"]["additionalContext"])

    def test_only_two_triggers(self):
        cfg = json.loads(self.cli("config", "codex"))["hooks"]
        self.assertEqual(list(cfg), ["SessionStart"])
        matcher = cfg["SessionStart"][0]["matcher"]
        for source in ("startup", "compact", "resume", "fork", "clear"):
            self.assertEqual(bool(re.search(matcher, source)), source in ("startup", "compact"))
        self.assertEqual(self.event(source="resume"), {})
        self.assertEqual(self.event(hook_event_name="UserPromptSubmit"), {})
        self.assertEqual(self.event(hook_event_name="PostCompact"), {})
        self.assertEqual(self.event(cwd=str(self.root)), {})
        self.assertEqual(self.event(cwd=""), {})
        self.assertFalse(self.show()[0].exists())

    def test_start_and_compact_handoff(self):
        self.cli("put", self.show()[1], body=NOTE)
        path, version, _ = self.show()
        start = self.event()["hookSpecificOutput"]["additionalContext"]
        self.assertEqual(start, self.cli("start").strip())
        self.assertNotIn(version, start)
        self.assertIn("handoff", start)
        stamp = path.stat().st_mtime_ns
        for _ in range(2):
            event = self.event(source="compact", session_id="same", transcript_path="not-readable")
            context = event["hookSpecificOutput"]["additionalContext"]
            self.assertEqual(context, self.cli("handoff").strip())
            self.assertEqual(context.count(version), 1)
            self.assertEqual(context.count("初赛接通第一幕"), 1)
        self.assertEqual(stamp, path.stat().st_mtime_ns)
        self.cli("put", version, body=NOTE.replace("仅在本机验证", "已确认实机通过"))
        self.assertIn("已确认实机通过", self.event()["hookSpecificOutput"]["additionalContext"])

    def test_rules_only_supplied_on_handoff(self):
        references = [p.read_text(encoding="utf-8-sig").strip() for p in (TEMPLATE, WRITING)]
        self.cli("put", self.show()[1], body=NOTE)
        for output in (self.cli("start"), self.cli("show"),
                       self.event("antigravity")["injectSteps"][0]["systemMessage"]["systemMessage"]):
            for ref in references:
                self.assertNotIn(ref, output)
        for output in (self.cli("handoff"), self.event(source="compact")["hookSpecificOutput"]["additionalContext"]):
            for ref in references:
                self.assertEqual(output.count(ref), 1)
            self.assertEqual(NOTE, json.loads(output.splitlines()[-2])["personal_project_notes"])
        self.assertEqual(self.show()[2], NOTE.strip())

    def test_rules_read_fresh_from_skill_not_project(self):
        self.tool = self.root / "技能 路径" / "scripts" / "memory.py"
        self.tool.parent.mkdir(parents=True)
        shutil.copyfile(TOOL, self.tool)
        (self.a / "references").mkdir()
        (self.a / "references" / WRITING.name).write_text("项目同名文件", encoding="utf8")
        self.assertTrue(self.cli("start"))
        self.cli("handoff", ok=False)
        self.assertEqual(self.event(source="compact"), {})
        rules = self.tool.parents[1] / "references" / WRITING.name
        rules.parent.mkdir()
        template = rules.with_name(TEMPLATE.name)
        rules.write_text("写作规范", encoding="utf8")
        shutil.copyfile(TEMPLATE, self.a / "references" / TEMPLATE.name)
        self.cli("handoff", ok=False)
        template.write_text("# i get it\n## 回答偏好\n", encoding="utf8")
        self.cli("handoff", ok=False)
        shutil.copyfile(TEMPLATE, template)
        rules.write_text("  ", encoding="utf8")
        self.cli("handoff", ok=False)
        for value in ("第一次更新", "第二次更新"):
            rules.write_text(value, encoding="utf8")
            output = self.cli("handoff")
            self.assertIn(value, output)
            self.assertNotIn("项目同名文件", output)
            self.assertNotIn(value, self.cli("start"))
        self.assertFalse(self.show()[0].exists())

    def test_template_guides_real_drafts_without_prefilling(self):
        path, version, _ = self.show()
        reference = TEMPLATE.read_text(encoding="utf8").strip()
        self.assertIn(reference, self.cli("handoff"))
        headings = "\n".join(s for s in reference.splitlines() if s.startswith("#"))
        self.assertEqual(headings, "\n".join(s for s in NOTE.splitlines() if s.startswith("#")))
        for incomplete in (reference, headings, NOTE.replace("## 我们要做的事", ""),
                           NOTE.replace("### 工作方式", "### 项目目标"),
                           NOTE.replace("### 遇到的困难", "### 成功标准"),
                           NOTE.replace("### 遇到的困难\n### 下一步", "### 下一步\n### 遇到的困难")):
            self.cli("put", version, body=incomplete, ok=False)
            self.assertFalse(path.exists())
        minimal = "# i get it\n## 我理解的用户\n### 沟通偏好\n- 先给结论\n## 我们要做的事\n## 我们做到哪里了"
        self.cli("put", version, body=minimal)
        self.cli("put", self.show()[1], body=minimal.replace("### 沟通偏好", "### 下一步"), ok=False)
        self.assertEqual(self.show()[2], minimal)
        self.assertEqual(self.cli("show").split("\n", 2)[2], path.read_text(encoding="utf8"))

    def test_legacy_phases_and_tree_remain_intact(self):
        old = ("# i get it\n\n## 回答偏好\n短句\n\n## 长期计划\n### 初赛\n原定两章\n"
               + TREE + "\n### 国赛\n未定\n\n## 进度与下一步\n### 初赛\n等反馈\n")
        path = self.show()[0]
        path.parent.mkdir(parents=True)
        path.write_text(old, encoding="utf8")
        version = self.show()[1]
        self.assertEqual(json.loads(self.cli("handoff").splitlines()[-2])["personal_project_notes"], old)
        for change in (old.replace(TREE, ""), old.replace("### 任务树", "### 完整任务树"),
                       old.replace("  - 操作教学", "  - 其他"), old.replace("    - 走路已验收\n", "")):
            self.cli("put", version, body=change, ok=False)
            self.assertEqual(self.show()[2], old.strip())
        new = old.replace("    - 走路已验收", "    - 走路已验收\n    - 跑步待验收")
        self.cli("put", version, body=new)
        self.assertEqual(self.show()[2], new.strip())

    def test_migration_keeps_exact_backup_and_rejects_stale_version(self):
        old = ("# i get it\n## 回答偏好\n短句\n## 长期计划\n### 项目目标\n"
               + TREE.replace("### 任务树", "### 完整任务树")
               + "### 成功标准\n未确认\n## 进度与下一步\n待核对\n")
        path, stale, _ = self.show()
        path.parent.mkdir(parents=True)
        path.write_bytes(old.replace("\n", "\r\n").encode("utf-8-sig"))
        original = path.read_bytes()
        version = self.show()[1]
        self.cli("put", version, body=NOTE, ok=False)
        self.cli("migrate", stale, body=NOTE, ok=False)
        self.cli("migrate", version, body=NOTE.replace("### 工作方式", "### 项目目标"), ok=False)
        self.assertEqual(path.read_bytes(), original)
        self.assertFalse(list(path.parent.glob("*.bak")))
        self.cli("migrate", version, body=NOTE)
        self.assertEqual(self.show()[2], NOTE.strip())
        self.assertEqual((path.parent / f"memory.before-user-goals-{version}.bak").read_bytes(), original)
        self.assertNotIn("未确认", self.cli("start"))
        self.cli("migrate", self.show()[1], body=NOTE.replace("- ◐ 初赛接通第一幕。", ""), ok=False)
        self.assertEqual(self.show()[2], NOTE.strip())

    def test_goals_can_change_status_without_a_log(self):
        old = NOTE.replace("- ◐ 初赛接通第一幕。", "- ◐ 故事连贯\n  - ○ 开头\n  - ○ 结局")
        self.cli("put", self.show()[1], body=old)
        new = old.replace("○ 开头", "✓ 开头")
        self.cli("put", self.show()[1], body=new)
        for bad in (new.replace("  - ✓ 开头\n", ""), new.replace("  - ○ 结局", "- ○ 结局"),
                    new.replace("故事连贯", "新目标"), new.replace("### 长期任务树", "### 重要决策与原因")):
            self.cli("put", self.show()[1], body=bad, ok=False)
        self.assertEqual(self.show()[2], new.strip())

    def test_history_can_grow_without_rewriting_previous_results(self):
        old = ("# i get it\n## 回答偏好\n短句\n## 长期计划\n" +
               TREE.replace("### 任务树", "### 完整任务树") + "## 进度与下一步\n仅在本机验证\n")
        path = self.show()[0]
        path.parent.mkdir(parents=True)
        path.write_text(old, encoding="utf8")
        path, version, _ = self.show()
        original = path.read_bytes()
        for lost in (
            old.replace(TREE.partition("\n")[2], "初赛结束。\n"),
            old.replace("    - 走路已验收\n", ""),
            old.replace("待验收", "用户验收通过", 1),
            old.replace("  - 夜景\n    - 待验收\n", "", 1),
            old.replace("    - 走路已验收", "  - 新任务\n    - 走路已验收"),
            old.replace("  - 操作教学", "- 操作教学"),
            old.replace("- 序章", "- 第二章", 1),
        ):
            with self.subTest(draft=lost):
                self.cli("put", version, body=lost, ok=False)
                self.assertEqual(path.read_bytes(), original)
        new = old.replace("    - 待验收", "    - 待验收\n    - 本机实测通过\n  - 雨景", 1)
        new = new.replace("仅在本机验证", "待确认 · 已问未答，夜景验收范围")
        self.cli("put", version, body=new)
        self.assertEqual(self.show()[2], new.strip())

    def test_antigravity_single_workspace_only(self):
        cfg = json.loads(self.cli("config", "antigravity"))["i-get-it"]
        self.assertEqual(list(cfg), ["SessionStart"])
        self.cli("put", self.show()[1], body=NOTE)
        self.assertEqual(self.event("antigravity", hookEventName="PreInvocation"), {})
        self.assertEqual(self.event("antigravity", rootConversationId="a", conversationId="b"), {})
        self.assertEqual(self.event("antigravity", workspacePaths=[str(self.b)]), {})
        self.assertEqual(self.event("antigravity", workspacePaths=[str(self.a),str(self.b)]), {})
        msg = self.event("antigravity")["injectSteps"][0]["systemMessage"]["systemMessage"]
        self.assertEqual(msg, self.cli("start").strip())


if __name__ == "__main__":
    unittest.main()
