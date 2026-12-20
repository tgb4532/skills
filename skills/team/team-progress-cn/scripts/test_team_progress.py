"""Offline CLI tests. All inputs and generated files live in a temporary project."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).with_name("build_progress_board.py").resolve()


def member(mid, task_id, title):
    return {
        "id": mid,
        "name": f"测试组-{mid}",
        "role": "工程",
        "updated_at": "2026-12-20",
        "branch": "develop" if mid == "lead" else f"feat/{mid}",
        "next_focus": "复验",
        "tasks": [
            {
                "id": task_id,
                "title": title,
                "status": "done",
                "priority": "P0",
                "milestone": "W1",
                "evidence": "离线测试通过",
            }
        ],
    }


class TeamProgressTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.data = self.root / "docs" / "progress"
        self.data.mkdir(parents=True)
        self.outputs = (self.root / "PROGRESS.md", self.data / "dashboard.html")
        self.write(
            "lead.json", member("lead", "L-01", "集成检查"), encoding="utf-8-sig"
        )
        self.write("member1.json", member("member1", "M1-01", "关卡调试"))

    def write(self, name, data, encoding="utf-8"):
        (self.data / name).write_text(
            json.dumps(data, ensure_ascii=False), encoding=encoding
        )

    def run_board(self, *args):
        return subprocess.run(
            [
                sys.executable,
                "-B",
                "-X",
                "utf8",
                str(SCRIPT),
                "--root",
                str(self.root),
                *args,
            ],
            cwd=self.root,
            text=True,
            encoding="utf-8",
            timeout=30,
            capture_output=True,
            check=False,
        )

    def generate(self):
        result = self.run_board()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        return tuple(p.read_text(encoding="utf-8") for p in self.outputs)

    def test_check_is_read_only(self):
        inputs = {p: p.read_bytes() for p in self.data.iterdir()}
        result = self.run_board("--check")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(
            inputs, {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        )

    def test_dynamic_members_and_optional_scenes(self):
        for output in self.generate():
            self.assertIn("集成检查", output)
            self.assertIn("关卡调试", output)
            self.assertNotIn("19 场", output)
        self.write("member7.json", member("member7", "M7-01", "新增成员任务"))
        self.write(
            "story_scenes.json",
            {
                "updated_at": "2026-12-20",
                "scenes": [
                    {
                        "id": "S-1",
                        "act": "开场",
                        "name": "首个场次",
                        "owners": "工程组",
                        "status": "done",
                        "note": "实机已通过",
                    },
                    {
                        "id": "S-2",
                        "act": "收尾",
                        "name": "末尾场次",
                        "owners": "关卡组",
                        "status": "blocked",
                        "note": "等待工程组发布",
                    },
                ],
            },
        )
        for output in self.generate():
            for text in ("新增成员任务", "首个场次", "末尾场次", "等待工程组发布"):
                self.assertIn(text, output)
            self.assertNotIn("19 场", output)

    def test_output_escaping(self):
        title = "画面|声音 </ScRiPt><p>外部文本</p>"
        self.write("member1.json", member("member1", "M1-01", title))
        md, page = self.generate()
        self.assertRegex(md, r"画面(?:\\\||&#124;|&#x7[cC];|&vert;)声音")
        self.assertIn("外部文本", page)
        self.assertNotIn("</script><p>外部文本", page.lower())

    def assert_rejected(self, name):
        previous = {p: p.read_bytes() for p in self.outputs}
        for args in (("--check",), ()):
            result = self.run_board(*args)
            log = result.stdout + result.stderr
            self.assertNotEqual(result.returncode, 0, log)
            self.assertIn(name, log)
            self.assertNotIn("Traceback", log)
            self.assertEqual(previous, {p: p.read_bytes() for p in self.outputs})

    def test_invalid_records_preserve_previous_outputs(self):
        self.generate()
        for changes in (
            {"status": "unknown"},
            {"evidence": "   "},
            {"evidence": None},
            {"status": "blocked"},
            {"status": "blocked", "blocked_by": "  "},
            {"id": "L-01"},
        ):
            with self.subTest(changes=changes):
                entry = member("member1", "M1-01", "新提交")
                entry["tasks"][0].update(changes)
                self.write("member1.json", entry)
                self.assert_rejected("member1.json")

    def test_invalid_json_preserves_previous_outputs(self):
        self.generate()
        (self.data / "lead.json").write_text('{"tasks": [', encoding="utf-8")
        self.assert_rejected("lead.json")

    def test_invalid_scene_preserves_previous_outputs(self):
        self.generate()
        scene = {
            "id": "S-1",
            "name": "场次",
            "act": "序幕",
            "owners": "工程组",
            "status": "typo",
            "note": "尚未通过",
        }
        self.write("story_scenes.json", {"updated_at": "2026-12-20", "scenes": [scene]})
        self.assert_rejected("story_scenes.json")

    def test_roster_scene_count_and_duplicate_ids(self):
        self.generate()
        for config in (
            {"members": ["lead.json", "missing.json"]},
            {"members": ["lead.json"]},
            {"scene_count": 1},
        ):
            self.write("board.json", config)
            self.assert_rejected(
                "missing.json"
                if "missing.json" in config.get("members", [])
                else "member1.json"
                if "members" in config
                else "story_scenes.json"
            )
        self.write("board.json", {"scene_count": 2})
        scene = {
            "id": "S1",
            "name": "初始",
            "act": "序幕",
            "owners": "一组",
            "status": "todo",
        }
        self.write("story_scenes.json", {"scenes": [scene, scene]})
        self.assert_rejected("story_scenes.json")

    def git(self, *args):
        result = subprocess.run(
            [
                "git",
                "-c",
                "user.email=test@example.invalid",
                "-c",
                "user.name=Test",
                "-c",
                "commit.gpgsign=false",
                "-c",
                "core.hooksPath=.git/disabled-hooks",
                *args,
            ],
            cwd=self.root,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=10,
            check=True,
        )
        return result.stdout.strip()

    def commit(self, subject):
        self.git("add", "docs/progress")
        self.git("commit", "-qm", subject)

    def seed(self):
        self.git("init", "-q", "-b", "develop")
        self.write(
            "board.json", {"title": "主项目", "members": ["lead.json", "member1.json"]}
        )
        self.commit("base")

    def snapshot(self, *args):
        result = self.run_board("--json", *args)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertFalse(any(p.exists() for p in self.outputs))
        return json.loads(result.stdout)

    def test_divergent_and_same_day_report_do_not_inflate_integration(self):
        self.seed()
        self.git("switch", "-qc", "feature-tmp")
        entry = member("member1", "M1-01", "关卡调试")
        entry["tasks"][0]["evidence"] = "新截图"
        entry["tasks"].append(
            {
                "id": "M1-02",
                "title": "新任务",
                "status": "done",
                "evidence": "测试分支通过",
            }
        )
        entry["next_focus"] = "交接测试"
        self.write("member1.json", entry)
        self.write("lead.json", member("lead", "L-01", "越界修改"))
        self.commit("feature")
        report = self.git("rev-parse", "HEAD")[:7]
        self.git("commit", "--allow-empty", "-qm", "later work")
        self.git("update-ref", "refs/remotes/origin/feat/member1", "HEAD")
        self.git("switch", "-q", "develop")
        self.write("lead.json", member("lead", "L-01", "集成检查二"))
        self.commit("integration")
        self.write("member1.json", entry)
        self.write("board.json", {"title": "本地预览"})
        view = self.snapshot("--integrated")
        git_info = view["members"][1]["_git"]
        self.assertEqual((git_info["unmerged"], git_info["behind"]), (2, 1))
        self.assertEqual(view["changes"][0]["hash"], report)
        self.assertNotEqual(git_info["hash"], report)
        self.assertEqual(view["tasks"]["done"], 2)
        self.assertEqual(view["title"], "主项目")
        self.assertEqual(
            [r["id"] for r in view["changes"]], ["M1-01", "M1-02", "member1"]
        )
        self.assertNotIn("越界修改", str(view))
        preview = self.snapshot()
        self.assertEqual(preview["tasks"]["done"], 3)
        self.assertIn("预览", preview["source"])

    def test_branch_missing_behind_in_sync_and_invalid_base(self):
        self.seed()
        g = self.snapshot("--integrated")["members"][1]["_git"]
        self.assertEqual((g["unmerged"], g["behind"], g["label"]), (None, None, "未知"))
        self.git("update-ref", "refs/remotes/origin/feat/member1", "HEAD")
        self.assertEqual(
            self.snapshot("--integrated")["members"][1]["_git"]["label"], "已同步"
        )
        self.write("lead.json", member("lead", "L-01", "基线已推进"))
        self.commit("integration")
        view = self.snapshot("--integrated")
        self.assertEqual(view["members"][1]["_git"]["label"], "落后 1")
        self.assertEqual(view["changes"], [])
        result = self.run_board("--integrated", "--base-ref", "nonexistent")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("nonexistent", result.stderr)
        self.assertFalse(any(p.exists() for p in self.outputs))

    def test_invalid_branch_report_isolated_from_integration(self):
        self.seed()
        self.git("switch", "-qc", "feat/member1")
        self.write("member1.json", {"tasks": []})
        self.commit("broken file on feature")
        view = self.snapshot("--integrated", "--base-ref", "develop")
        self.assertIn("自报未计入", view["members"][1]["_git"]["note"])
        self.assertEqual(view["tasks"]["done"], 2)
        self.assertEqual(view["changes"], [])


if __name__ == "__main__":
    unittest.main()
