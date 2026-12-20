"""Offline CLI tests. All inputs and generated files live in a temporary project."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).with_name("review_requests.py").resolve()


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

    def run_cli(self, *args):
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

    def inspect_json(self):
        result = self.run_cli("--json")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(any(p.exists() for p in self.outputs))
        return json.loads(result.stdout)

    def test_check_is_read_only(self):
        inputs = {p: p.read_bytes() for p in self.data.iterdir()}
        result = self.run_cli("--check")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(
            inputs, {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        )

    def test_dynamic_members_and_optional_scenes(self):
        result = self.inspect_json()
        self.assertIn("集成检查", str(result))
        self.assertIn("关卡调试", str(result))
        self.assertEqual(result["scenes"], [])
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
        result = self.inspect_json()
        for text in ("新增成员任务", "首个场次", "末尾场次", "等待工程组发布"):
            self.assertIn(text, str(result))
        self.assertEqual(result["acceptance"]["total"], 2)

    def test_no_reports_or_ordinary_updates(self):
        self.write("member1.json", member("member1", "M1-01", "画面 | 声音"))
        result = self.run_cli()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "")
        self.assertFalse(any(p.exists() for p in self.outputs))
        self.assertIn("画面 | 声音", str(self.inspect_json()))

    def assert_rejected(self, name):
        previous = {p: p.read_bytes() for p in self.data.iterdir()}
        for args in (("--check",), ()):
            result = self.run_cli(*args)
            log = result.stdout + result.stderr
            self.assertNotEqual(result.returncode, 0, log)
            self.assertIn(name, log)
            self.assertNotIn("Traceback", log)
            self.assertEqual(previous, {p: p.read_bytes() for p in self.data.iterdir()})
            self.assertFalse(any(p.exists() for p in self.outputs))

    def test_invalid_records_preserve_previous_outputs(self):
        self.inspect_json()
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
        self.inspect_json()
        (self.data / "lead.json").write_text('{"tasks": [', encoding="utf-8")
        self.assert_rejected("lead.json")

    def test_invalid_scene_preserves_previous_outputs(self):
        self.inspect_json()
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
        self.inspect_json()
        for config in (
            {"members": ["lead.json", "missing.json"]},
            {"members": ["lead.json"]},
            {"scene_count": 1},
        ):
            self.write("reviews.json", config)
            self.assert_rejected(
                "missing.json"
                if "missing.json" in config.get("members", [])
                else "member1.json"
                if "members" in config
                else "story_scenes.json"
            )
        self.write("reviews.json", {"scene_count": 2})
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
            "reviews.json", {"title": "主项目", "members": ["lead.json", "member1.json"]}
        )
        self.commit("base")

    def snapshot(self, *args):
        result = self.run_cli("--json", *args)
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
        self.write("reviews.json", {"title": "本地预览"})
        view = self.snapshot("--integrated")
        git_info = view["members"][1]["_git"]
        self.assertEqual((git_info["unmerged"], git_info["behind"]), (2, 1))
        self.assertNotEqual(git_info["hash"], report)
        self.assertEqual(view["tasks"]["done"], 2)
        self.assertEqual(view["title"], "主项目")
        self.assertFalse(view["changes"])
        self.assertNotIn("越界修改", str(view))
        preview = self.snapshot()
        self.assertEqual(preview["tasks"]["done"], 3)
        self.assertIn("预览", preview["source"])

    def queue(self, **settings):
        self.write("reviews.json", {"title": "主项目", "members": ["lead.json", "member1.json"],
                                  "review_queue": settings})

    def point_feature(self):
        sha = self.git("rev-parse", "HEAD")
        self.git("update-ref", "refs/remotes/origin/feat/member1", sha)
        return sha

    def test_resolved_dependency_requires_integrated_fix_and_unchanged_task(self):
        self.seed()
        m = member("member1", "M1-01", "任务甲")
        m["tasks"][0].update(status="blocked", blocked_by="旧入口")
        self.write("member1.json", m)
        self.commit("blocked report")
        self.git("switch", "-qc", "feat/member1")
        self.git("commit", "--allow-empty", "-qm", "connect entry")
        sha = self.point_feature()
        self.git("switch", "-q", "develop")
        self.queue(resolved_blockers=[dict(member="member1", task="M1-01", head=sha, next_step="请实测")])
        self.assertEqual(len(self.snapshot("--integrated")["blockers"]), 1)
        self.git("merge", "--ff-only", sha)
        view = self.snapshot("--integrated")
        self.assertFalse(view["blockers"])
        self.assertIn("请实测", view["resolved_blockers"]["M1-01"])
        self.assertEqual(view["tasks"]["done"], 1)
        self.assertEqual(view["tasks"]["blocked"], 1)
        m["tasks"][0]["blocked_by"] = "新阻塞"
        self.write("member1.json", m)
        self.commit("different blocker")
        self.assertEqual(self.snapshot("--integrated")["blockers"][0]["why"], "新阻塞")

    def test_catalog_snapshots_use_the_same_revision_and_preserve_legacy(self):
        self.seed()
        original = self.git("rev-parse", "HEAD")
        spec = member("member1", "M1-01", "样件")
        spec.pop("updated_at")
        spec["tasks"] = [dict(id="M1-01", title="样件"), dict(id="M1-02", title="新任务")]
        spec["archived_tasks"] = [dict(id="M1-00", title="历史")]
        catalog = self.root / "docs/tasks/member1.json"
        catalog.parent.mkdir()
        catalog.write_text(json.dumps(spec), "utf8")
        self.git("add", "docs/tasks")
        report = dict(id="member1", tasks=[dict(id="M1-00", status="done", evidence="旧记录"),
                                           dict(id="M1-01", status="in_progress")])
        self.write("member1.json", report)
        self.write("reviews.json", {"members": ["lead.json", "member1.json"], "review_queue": {}})
        self.commit("separate")
        integrated = self.snapshot("--integrated")
        m = integrated["members"][1]
        self.assertEqual([t["status"] for t in m["tasks"]], ["in_progress", "todo"])
        self.assertEqual(m["archived_tasks"][0]["evidence"], "旧记录")
        self.assertEqual(integrated["tasks"]["total"], 3)
        old = self.snapshot("--integrated", "--base-ref", original)
        self.assertEqual(old["members"][1]["tasks"][0]["title"], "关卡调试")
        self.git("switch", "-qc", "feat/member1")
        report["tasks"][1].update(status="in_review", evidence="操作和复位")
        self.write("member1.json", report)
        self.commit("提验 M1-01")
        sha = self.point_feature()
        self.git("switch", "-q", "develop")
        spec["tasks"][0]["title"] = "更名"
        catalog.write_text(json.dumps(spec), "utf8")
        self.git("commit", "-qam", "lead edits catalog only")
        view = self.snapshot("--integrated")
        self.assertEqual(view["members"][1]["tasks"][0]["title"], "更名")
        self.assertEqual(view["changes"][0]["title"], "样件")
        self.assertEqual(view["changes"][0]["commit"], sha)
        self.git("switch", "-q", "feat/member1")
        self.git("merge", "-q", "--no-edit", "develop")
        self.assertEqual(self.inspect_json()["members"][1]["tasks"][0],
                         dict(id="M1-01", title="更名", status="in_review", evidence="操作和复位"))

    def test_return_then_resubmit_only_one_task_and_pin_approved_version(self):
        self.seed()
        m = member("member1", "M1-01", "任务甲")
        m["tasks"][0].update(status="in_review", evidence="入口甲")
        m["tasks"].append(dict(m["tasks"][0], id="M1-02", title="任务乙", evidence="入口乙"))
        self.write("member1.json", m)
        self.commit("integrated tasks")
        self.git("switch", "-qc", "feat/member1")
        self.git("commit", "--allow-empty", "-qm", "提验 M1-01")
        self.git("commit", "--allow-empty", "-qm", "提验 M1-02")
        first = self.point_feature()
        self.git("switch", "-q", "develop")
        returned = [dict(member="member1", head=first, tasks=["M1-01", "M1-02"])]
        self.queue(returned=returned)
        view = self.snapshot("--integrated")
        self.assertTrue(view["local_review_filter"])
        self.assertEqual(view["returned_tasks"], ["M1-01", "M1-02"])
        self.assertEqual(view["changes"], [])
        self.assertNotIn("explicit_reviews", self.snapshot("--integrated", "--base-ref", "HEAD"))
        self.commit("reject old versions")
        self.git("switch", "-q", "feat/member1")
        m["next_focus"] = "日常更新"
        m["tasks"][0]["evidence"] = "修复后按 F6"
        self.write("member1.json", m)
        self.commit("daily update")
        self.point_feature()
        self.assertFalse(self.snapshot("--integrated")["changes"])
        self.git("commit", "--allow-empty", "-qm", "提验 M1-01")
        sha = self.point_feature()
        m["tasks"][0]["evidence"] = "尚未提验的下一版"
        self.write("member1.json", m)
        self.commit("ordinary push")
        self.point_feature()
        view = self.snapshot("--integrated")
        self.assertEqual(view["returned_tasks"], ["M1-02"])
        self.assertEqual([r["id"] for r in view["changes"]], ["M1-01"])
        self.assertEqual(view["changes"][0]["commit"], sha)
        self.assertEqual(view["changes"][0]["detail"], "修复后按 F6")
        self.assertEqual(view["tasks"]["done"], 1)
        self.git("switch", "-q", "develop")
        self.queue(returned=returned, approved=[dict(member="member1", task="M1-01", head=sha,
                                                    verification="已从场景复验")])
        self.commit("verified exact version")
        view = self.snapshot("--integrated")
        self.assertFalse(view["changes"])
        self.assertEqual(view["approved"][0]["commit"], sha)
        self.assertEqual(view["tasks"]["done"], 1)
        self.git("switch", "-q", "feat/member1")
        self.git("commit", "--allow-empty", "-qm", "提验 M1-01")
        next_sha = self.point_feature()
        view = self.snapshot("--integrated")
        self.assertNotEqual(next_sha, sha)
        self.assertEqual([r["commit"] for r in view["changes"]], [next_sha])
        self.assertFalse(view["approved"])
        self.git("switch", "-q", "develop")
        self.git("merge", "--no-ff", "-qm", "integrate", next_sha)
        self.assertFalse(self.snapshot("--integrated")["changes"])

    def test_start_day_fetches_once_and_ack_is_local(self):
        self.seed()
        self.queue(check_submissions=False)
        self.commit("enable explicit review")
        self.git("remote", "add", "origin", ".")
        self.git("switch", "-qc", "feat/member1")
        m = member("member1", "M1-01", "第一场")
        m["tasks"][0].update(status="in_review", evidence="F6 从门口起步")
        self.write("member1.json", m)
        self.commit("提验 M1-01")
        first = self.git("rev-parse", "HEAD")
        self.git("switch", "-q", "develop")
        self.assertEqual([x["commit"] for x in self.snapshot("--start-day")], [first])
        self.assertEqual(self.snapshot("--start-day"), [])
        self.assertEqual([x["commit"] for x in self.snapshot("--new")], [first])
        self.assertNotEqual(self.run_cli("--ack", first[:7]).returncode, 0)
        self.assertEqual(self.run_cli("--ack", first).returncode, 0)
        self.assertEqual(self.snapshot("--new"), [])
        self.assertEqual(self.snapshot("--integrated")["changes"][0]["commit"], first)
        self.assertEqual(self.git("status", "--porcelain"), "")
        self.git("switch", "-q", "feat/member1")
        self.git("commit", "--allow-empty", "-qm", "daily")
        self.point_feature()
        self.assertEqual(self.snapshot("--new"), [])
        self.git("commit", "--allow-empty", "-qm", "提验 M1-01")
        second = self.git("rev-parse", "HEAD")
        self.git("switch", "-q", "develop")
        self.assertEqual(self.snapshot("--start-day"), [])
        mark = self.root / ".git/team-progress-cn/notifications/last-check"
        mark.write_text("2001-01-01", encoding="ascii")
        self.assertEqual([r["commit"] for r in self.snapshot("--start-day")], [second])
        self.assertNotEqual(self.run_cli("--ack", first).returncode, 0)
        self.assertFalse(any(p.exists() for p in self.outputs))

    def test_refresh_failure_does_not_consume_today(self):
        self.seed()
        self.queue()
        self.commit("enable requests")
        self.git("remote", "add", "origin", "./missing-remote")
        self.assertNotEqual(self.run_cli("--start-day").returncode, 0)
        self.assertFalse((self.root / ".git/team-progress-cn/notifications/last-check").exists())
        self.git("remote", "set-url", "origin", ".")
        self.assertEqual(self.snapshot("--start-day"), [])

    def test_local_only_submission_does_not_notify(self):
        self.seed()
        self.queue()
        self.commit("enable requests")
        self.git("switch", "-qc", "feat/member1")
        m = member("member1", "M1-01", "local")
        m["tasks"][0].update(status="in_review", evidence="F6")
        self.write("member1.json", m)
        self.commit("提验 M1-01")
        self.git("switch", "-q", "develop")
        self.assertEqual(self.snapshot("--new"), [])
        self.assertEqual(self.run_cli("--integrated").stdout, "")

    def test_legacy_config_cannot_mask_duplicate_settings(self):
        self.seed()
        self.queue()
        (self.data / "reviews.json").rename(self.data / "board.json")
        self.commit("old configuration")
        self.assertTrue(self.snapshot("--integrated", "--base-ref", "HEAD")["explicit_reviews"])
        self.queue()
        self.assert_rejected("reviews.json")

    def test_review_requires_explicit_task_and_trusted_guard(self):
        self.seed()
        self.queue(check_submissions=True)
        tools = self.root / "tools"
        tools.mkdir()
        policy = {"base":"develop", "release":"main", "remote":"origin",
                  "godot_playtests":{}, "members":{"feat/member1":{
                      "id":"member1","module":"art","allow":["art/"]}}}
        (tools / "team_policy.json").write_text(json.dumps(policy), "utf8")
        self.git("add", "tools")
        self.commit("enable gate")
        self.git("switch", "-qc", "feat/member1")
        m = member("member1", "M1-01", "任务甲")
        m["tasks"][0].update(status="in_review", evidence="入口甲")
        self.write("member1.json", m)
        self.commit("提验 M1-01")
        valid = self.point_feature()
        view = self.snapshot("--integrated")
        self.assertEqual(view["review_issues"], [])
        self.assertEqual(view["changes"][0]["commit"], valid)
        self.git("commit", "--allow-empty", "-qm", "提验 M2-03")
        self.point_feature()
        view = self.snapshot("--integrated")
        self.assertEqual([r["commit"] for r in view["changes"]], [valid])
        self.assertIn("M2-03", view["review_issues"][0])
        (self.root / "art").mkdir()
        (self.root / "art" / "motion.gd").write_text("extends Node", "utf8")
        self.git("add", "art")
        self.commit("提验 M1-01")
        self.point_feature()
        view = self.snapshot("--integrated")
        self.assertEqual(view["changes"], [])
        self.assertIn("待补实机场景", str(view["review_issues"]))

    def test_bad_review_config_cannot_overwrite_outputs(self):
        self.seed()
        self.inspect_json()
        self.queue(returned=[dict(member="member1", head="HEAD", tasks=["M1-01"])])
        self.assert_rejected("reviews.json")
        self.queue(approved=[dict(member="member1", head="1"*40, task="M1-01")])
        self.assert_rejected("reviews.json")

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
        result = self.run_cli("--integrated", "--base-ref", "nonexistent")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("nonexistent", result.stderr)
        self.assertFalse(any(p.exists() for p in self.outputs))

    def test_invalid_branch_report_isolated_from_integration(self):
        self.seed()
        self.git("switch", "-qc", "feat/member1")
        self.write("member1.json", {"tasks": []})
        self.commit("broken file on feature")
        view = self.snapshot("--integrated", "--base-ref", "develop")
        self.assertEqual(view["members"][1]["_git"]["note"], "仅有本地分支")
        self.assertEqual(view["tasks"]["done"], 2)
        self.assertEqual(view["changes"], [])


if __name__ == "__main__":
    unittest.main()
