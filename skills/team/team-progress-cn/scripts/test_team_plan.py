"""Small examples with no real team data or network access."""
from datetime import date
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from review_requests import integrated_approvals, resolved_dependencies
from team_plan import brief, validate_plan


class ScheduleTest(unittest.TestCase):
    def setUp(self):
        self.task = dict(id="T", title="首屏", priority="P0", milestone="W1", status="todo")
        self.member = dict(id="a", name="甲", tasks=[self.task], archived_tasks=[dict(id="old")])
        self.data = dict(source="test", members=[self.member], scenes=[dict(id="X", status="todo")],
                         changes=[], approved=[])
        self.plan = dict(start_date=None, stages_per_week=[2, 2, 2],
                         stages=[dict(id=f"S{i}", week=f"W{(i+1)//2}", goal="体验", test="按键",
                                      scenes=["X"] if i == 1 else []) for i in range(1,7)],
                         requirements=[dict(id="R", stage="S1", goal="开局", test="能重来", tasks=["T"])],
                         baseline=[], focus={"a": "T"}, ideas=[], changes=[], verified={})

    def view(self, **options):
        return brief(self.plan, self.data, **options)

    def test_relative_weeks_and_overdue(self):
        self.assertIsNone(self.view()["people"][0]["work"][0]["due"])
        self.assertFalse(self.view()["risks"])
        self.plan["start_date"] = "2026-01-01"
        self.assertFalse(self.view(today=date(2026,1,7))["risks"])
        self.assertTrue(self.view(today=date(2026,1,8))["risks"])
        self.data["changes"].append(dict(id="T"))
        self.assertFalse(self.view(today=date(2026,1,8))["risks"])
        self.plan["start_date"] = "2026-02-30"
        with self.assertRaises(ValueError):
            self.view()

    def test_invalid_scope_or_dates(self):
        for key, value in (("focus", {"a": "old"}), ("focus", {"b": "T"}),
                           ("stages_per_week", [2, 1, 3]), ("requirements", []),
                           ("ideas", [dict(id="I", goal="A", reason="B", tasks=["T"])]),
                           ("changes", [dict(id="C", summary="改", tasks=["missing"])]),
                           ("verified", {"S1": {"commit":"short"}})):
            with self.subTest(key=key), self.assertRaises(ValueError):
                validate_plan({**self.plan, key:value}, [self.member], self.data["scenes"])
        for week in ("W2","W4",""):
            self.task["milestone"] = week
            with self.assertRaisesRegex(ValueError,"排期"):
                self.view()

    def test_no_duplicate_or_retired_work(self):
        for code in ("T", "old", "unknown"):
            self.plan["requirements"][0]["tasks"] = ["T", code]
            with self.assertRaises(ValueError):
                self.view()
        self.plan["requirements"][0]["tasks"] = ["T"]
        self.plan["stages"][1]["scenes"] = ["X"]
        with self.assertRaisesRegex(ValueError, "场次"):
            self.view()

    def test_change_notice_is_scoped_and_history_survives(self):
        self.plan["changes"] = [dict(id="C1", summary="不用重复做", tasks=["old"])]
        self.assertEqual(self.view()["people"][0]["changes"], ["不用重复做"])
        self.assertEqual(len(self.view()["people"][0]["work"]), 1)

    def test_separate_task_scene_and_stage(self):
        self.task["status"] = "done"
        self.assertFalse(self.view()["stages"][0]["passed"])
        self.data["scenes"][0]["status"] = "done"
        self.assertFalse(self.view()["stages"][0]["passed"])
        self.plan["verified"]["S1"] = dict(commit="a"*40, evidence="重开一次")
        self.assertTrue(self.view()["stages"][0]["passed"])
        self.assertFalse(self.view()["stages"][1]["passed"])

    def test_submissions_and_branch_signals_cannot_mark_done(self):
        self.task["status"] = "in_review"
        self.data["returned_tasks"] = ["T"]
        def state(**options):
            return self.view(**options)["people"][0]["work"][0]["status"]
        self.assertEqual(state(), "待修改")
        self.assertEqual(state(signals={"T":{"status":"done"}}), "待修改")
        self.assertEqual(state(signals={"T":{"status":"blocked","blocked_by":"缺素材"}}), "需要协助")
        self.data["approved"] = [dict(id="T")]
        self.assertEqual(state(), "通过待合入")
        self.assertFalse(self.view()["pending"])

    def test_renaming_a_task_does_not_revive_old_dependency(self):
        sha = "b"*40
        self.task.update(status="blocked", blocked_by="缺文件", evidence="旧题")
        old = dict(self.task, title="旧名称", milestone="W4")
        rows = [dict(member="a", task="T", head=sha, next_step="重测")]
        with patch("review_requests.query", return_value=sha), patch(
                "review_requests.report_at", return_value={"tasks":[old]}):
            self.assertIn("T", resolved_dependencies(None, "a", self.member, sha, rows))
            self.task["blocked_by"] = "另一个困难"
            self.assertFalse(resolved_dependencies(None, "a", self.member, sha, rows))

    def test_optional_short_schedule(self):
        self.plan["stages_per_week"] = [1]
        self.plan["stages"] = self.plan["stages"][:1]
        self.assertEqual(len(self.view()["stages"]), 1)

    def test_rescheduling_retains_only_unchanged_reviewed_work(self):
        sha = "7"*40
        self.task.update(status="in_review", evidence="第二次实测")
        approved = dict(self.task, milestone="W3", evidence="第一次实测")
        policy = ({}, {("a", "T", sha): "验过"}, True)
        with patch("review_requests.query", side_effect=[sha, "提验 T"] * 2), patch(
                "review_requests.request_at", return_value=approved):
            integrated_approvals(None, "a", self.member, sha, policy)
            self.assertEqual(self.task["status"], "in_review")
            self.task["evidence"] = approved["evidence"]
            integrated_approvals(None, "a", self.member, sha, policy)
            self.assertEqual(self.task["status"], "done")


if __name__ == "__main__":
    unittest.main()
