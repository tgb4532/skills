"""Offline CLI regression tests using isolated homes and synthetic conversations."""

import datetime as dt
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().with_name("skill_usage_stats.py")
SESSION = "12345678-0000-4000-8000-000000000000"
TURN = "87654321-0000-4000-8000-000000000000"
MARKER = "📌 本轮使用 Skill："
PRIVATE = "conversation-text-must-not-be-exported"


def timestamp(days_ago=0):
    return (dt.datetime.now().astimezone() - dt.timedelta(days=days_ago)).isoformat()


def write_lines(path, records, *, append=False, ascii_only=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a" if append else "w", encoding="utf-8") as stream:
        for record in records:
            stream.write(json.dumps(record, ensure_ascii=ascii_only) + "\n")


def codex(kind, **payload):
    return {"type": kind, "timestamp": timestamp(), "payload": payload}


def ag(index, kind, content="", **extra):
    return {
        "type": kind,
        "source": "USER" if kind == "USER_INPUT" else "MODEL",
        "step_index": index,
        "created_at": timestamp(),
        "content": content,
        **extra,
    }


class UsageTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        self.project = self.home / "示例组" / "游戏项目"
        (self.project / ".git").mkdir(parents=True)
        self.stats = self.home / ".gemini/config/local-stats"
        self.log = self.stats / "skill-usage.jsonl"
        self.page = self.stats / "skill-usage.html"
        self.rollout = self.home / (
            f".codex/sessions/2026/01/01/rollout-2026-01-01T01-00-00-{SESSION}.jsonl"
        )
        self.transcript = self.home / (
            f".gemini/antigravity/brain/{SESSION}/.system_generated/logs/transcript.jsonl"
        )
        # Do not inherit any client-specific search paths or real home locations.
        self.env = {
            k: v
            for k, v in os.environ.items()
            if k.upper() in {"PATH", "SYSTEMROOT", "WINDIR", "PATHEXT", "COMSPEC"}
        }
        self.env.update(
            USERPROFILE=str(self.home),
            HOME=str(self.home),
            CODEX_HOME=str(self.home / ".codex"),
            APPDATA=str(self.home / "AppData"),
            LOCALAPPDATA=str(self.home / "Local"),
            TMPDIR=str(self.home),
            TEMP=str(self.home),
            TMP=str(self.home),
            PYTHONIOENCODING="utf-8",
        )
        self.readme = self.install(self.home / ".agents/skills", "research-cn")

    def install(self, root, name):
        path = root / name / "SKILL.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            f"---\nname: {name}\ndescription: test\n---\n", encoding="utf-8"
        )
        return path

    def cli(self, *args, fail=False):
        result = subprocess.run(
            [sys.executable, "-B", "-X", "utf8", str(SCRIPT), *map(str, args)],
            cwd=self.project,
            env=self.env,
            timeout=20,
            check=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        details = result.stdout + result.stderr
        self.assertNotIn("Traceback", details)
        if fail:
            self.assertNotEqual(result.returncode, 0, details)
        else:
            self.assertEqual(result.returncode, 0, details)
        return result.stdout

    def report(self, *args):
        return json.loads(self.cli("report", "--json", *args))

    def codex_turn(self, turn=TURN):
        cwd = str(self.project)
        command = f"Get-Content -LiteralPath '{self.readme.as_posix()}'"
        return [
            codex("event_msg", type="task_started", turn_id=turn),
            codex("turn_context", cwd=cwd, turn_id=turn),
            codex(
                "event_msg",
                type="user_message",
                message=PRIVATE + MARKER + "user-example",
            ),
            codex(
                "response_item",
                type="function_call_output",
                output=MARKER + "tool-example",
            ),
            codex(
                "response_item",
                type="function_call",
                name="exec_command",
                arguments=json.dumps({"cmd": command}),
            ),
            codex(
                "response_item",
                type="custom_tool_call",
                name="exec",
                input="await tools.exec_command({cmd:" + json.dumps(command) + "})",
            ),
        ]

    def seed_codex(self):
        meta = codex("session_meta", id=SESSION, cwd=str(self.project))
        write_lines(self.rollout, [meta, *self.codex_turn()])

    def test_codex_rescan_and_append(self):
        self.seed_codex()
        self.cli("scan")
        self.cli("scan")
        events = self.report()["events"]
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["client"], "codex")
        self.assertEqual(events[0]["project"], self.project.name)
        self.assertEqual(events[0]["skills"], ["research-cn"])
        write_lines(self.rollout, self.codex_turn("second-turn"), append=True)
        self.cli("scan")
        self.assertEqual(len(self.report()["events"]), 2)
        self.assertNotIn(PRIVATE, self.log.read_text(encoding="utf-8"))

    def test_antigravity_escaped_json_and_role_filter(self):
        rows = [
            ag(0, "USER_INPUT", PRIVATE + "\n" + MARKER + "user-example"),
            ag(1, "GENERIC", MARKER + "tool-example"),
            ag(
                2,
                "PLANNER_RESPONSE",
                tool_calls=[
                    {"name": "read_file", "args": {"Path": self.readme.as_posix()}}
                ],
            ),
            ag(
                3,
                "PLANNER_RESPONSE",
                "完成\n"
                + MARKER
                + "research-cn（查询）、`pages:write-page`、skill-curator-cn",
            ),
        ]
        write_lines(self.transcript, rows, ascii_only=True)
        self.cli("scan")
        self.cli("scan")
        events = self.report()["events"]
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["client"], "antigravity")
        self.assertCountEqual(events[0]["skills"], ["research-cn", "pages:write-page"])
        self.assertNotIn(PRIVATE, self.log.read_text(encoding="utf-8"))

    def test_manual_and_automatic_share_turn_in_both_orders(self):
        self.seed_codex()
        log = [
            "log",
            "--project",
            self.project.name,
            "--client",
            "codex",
            "--session",
            SESSION,
            "--turn",
            TURN,
            "--skills",
            "research-cn,extra-cn",
        ]
        self.cli(*log)
        self.cli("scan")
        self.cli(*log)
        events = self.report()["events"]
        self.assertEqual(len(events), 1)
        self.assertCountEqual(events[0]["skills"], ["research-cn", "extra-cn"])

    def test_preserve_legacy_bytes_and_avoid_reimport(self):
        rows = [ag(0, "USER_INPUT"), ag(1, "PLANNER_RESPONSE", MARKER + "research-cn")]
        write_lines(self.transcript, rows)
        old = {
            "source": "antigravity_scan",
            "project": "legacy",
            "skills": ["research-cn"],
            "ts": rows[1]["created_at"][:19],
            "dedup_key": f"antigravity:{SESSION}:L1:research-cn",
        }
        self.stats.mkdir(parents=True)
        prefix = (json.dumps(old) + "\r\n").encode()
        self.log.write_bytes(prefix)
        self.cli("scan")
        self.cli("log", "--project", "new", "--skills", "new-skill")
        self.assertTrue(self.log.read_bytes().startswith(prefix))
        events = self.report()["events"]
        self.assertEqual(len(events), 2)
        self.assertCountEqual(
            [s for e in events for s in e["skills"]], ["research-cn", "new-skill"]
        )

    def test_exact_project_and_skill_names(self):
        self.cli(
            "log",
            "--project",
            "app",
            "--skills",
            "research-cn、research-cn，SKILL-CURATOR-CN，pages:write-page",
        )
        self.cli("log", "--project", "app-2", "--skills", "wrong-project")
        events = self.report("--project", "app")["events"]
        self.assertEqual(len(events), 1)
        self.assertCountEqual(events[0]["skills"], ["research-cn", "pages:write-page"])

    def test_inventory(self):
        self.install(self.home / ".gemini/config/skills", "antigravity-only")
        self.install(self.home / ".codex/skills", "codex-only")
        self.install(self.project / ".agents/skills", "project-only")
        self.install(self.home / ".agents/skills", "skill-curator-cn")
        names = self.report()["installed"]
        self.assertTrue(
            {"antigravity-only", "codex-only", "research-cn", "project-only"}
            <= set(names)
        )
        self.assertNotIn("skill-curator-cn", names)

    def test_damaged_records_and_date_window(self):
        rows = [
            None,
            [],
            {"skills": None},
            {"skills": "letters", "ts": timestamp()},
            {"skills": ["invalid-time"], "ts": "broken"},
            {"skills": ["missing-time"]},
            {"skills": ["old-skill"], "ts": timestamp(30)},
            {"project": "demo", "skills": ["recent-skill"], "ts": timestamp(1)},
        ]
        write_lines(self.log, rows)
        with self.log.open("ab") as stream:
            stream.write(b'{"incomplete":')
        events = self.report("--days", "7")["events"]
        self.assertEqual([e["skills"] for e in events], [["recent-skill"]])

    def test_reject_repo_log_path(self):
        target = self.project / "deep/path/stats.jsonl"
        self.cli(
            "--log-file",
            target,
            "log",
            "--project",
            "demo",
            "--skills",
            "demo-cn",
            fail=True,
        )
        self.assertFalse(target.exists())

    def test_cross_client_events_and_project_identity(self):
        shared = self.home / "nested" / "游戏项目"
        (shared / ".git").mkdir(parents=True)
        claude = self.home / ".claude/projects/demo/a.jsonl"
        cursor = self.home / ".cursor/projects/demo/agent-transcripts/b.jsonl"
        write_lines(
            claude,
            [
                {
                    "type": "user",
                    "uuid": "1",
                    "sessionId": "A",
                    "cwd": str(shared),
                    "timestamp": timestamp(),
                    "message": {"role": "user", "content": "demo"},
                },
                {
                    "type": "assistant",
                    "sessionId": "A",
                    "timestamp": timestamp(),
                    "message": {
                        "role": "assistant",
                        "content": [
                            {
                                "type": "tool_use",
                                "name": "Skill",
                                "input": {"skill": "claude-example"},
                            }
                        ],
                    },
                },
            ],
        )
        write_lines(
            cursor,
            [
                {
                    "role": "user",
                    "id": "1",
                    "timestamp": timestamp(),
                    "cwd": str(self.project),
                    "content": MARKER + "fake-cn",
                },
                {
                    "role": "assistant",
                    "timestamp": timestamp(),
                    "message": {
                        "content": [{"type": "text", "text": MARKER + "cursor-example"}]
                    },
                },
            ],
        )
        self.cli("scan")
        events = self.report()["events"]
        self.assertCountEqual(
            [e["skills"] for e in events], [["claude-example"], ["cursor-example"]]
        )
        self.assertEqual(len({e["project"] for e in events}), 2)
        self.assertEqual(len({e["project_id"] for e in events}), 2)

    def test_split_line_then_new_evidence_in_same_turn(self):
        self.seed_codex()
        self.cli("scan")
        line = (
            json.dumps(
                codex(
                    "response_item",
                    type="message",
                    role="assistant",
                    content=[
                        {
                            "type": "output_text",
                            "text": MARKER + "research-cn、second-cn",
                        }
                    ],
                )
            ).encode()
            + b"\n"
        )
        with self.rollout.open("ab") as f:
            f.write(line[:50])
        self.cli("scan")
        self.assertEqual(self.report()["events"][0]["skills"], ["research-cn"])
        with self.rollout.open("ab") as f:
            f.write(line[50:])
        self.cli("scan")
        self.cli("scan", "--full")
        events = self.report()["events"]
        self.assertEqual(len(events), 1)
        self.assertCountEqual(events[0]["skills"], ["research-cn", "second-cn"])

    def test_fork_history_not_counted(self):
        records = [
            codex(
                "session_meta",
                id=SESSION,
                cwd=str(self.project),
                subagent_history_start_ordinal=2,
            ),
            codex("session_meta", id="parent"),
            codex("response_item", type="skill_call", name="parent-skill"),
            codex("event_msg", type="task_started", turn_id=TURN),
            codex("response_item", type="skill_call", name="child-skill"),
        ]
        for n, record in enumerate(records):
            record["ordinal"] = n
        write_lines(self.rollout, records)
        self.cli("scan")
        self.cli(
            "log",
            "--project",
            "demo",
            "--skills",
            "child-skill",
            "--client",
            "codex",
            "--turn",
            TURN,
            "--session",
            SESSION,
        )
        self.assertEqual(
            [e["skills"] for e in self.report()["events"]], [["child-skill"]]
        )

    def test_plugin_inventory_and_exclusion(self):
        self.install(
            self.home / ".codex/plugins/cache/provider/addon/1/skills", "plugin-example"
        )
        self.seed_codex()
        self.cli("--exclude", "research-cn", "scan")
        data = self.report()
        self.assertIn("plugin-example", data["installed"])
        self.assertEqual(data["events"], [])

    def test_notes_and_injected_html_not_exported(self):
        label = "test</script><img src=x>"
        write_lines(
            self.log,
            [
                {
                    "project": label,
                    "skills": ["example-cn"],
                    "ts": timestamp(),
                    "note": PRIVATE,
                }
            ],
        )
        self.cli("dashboard")
        page = self.page.read_text(encoding="utf8")
        self.assertNotIn(PRIVATE, page)
        self.assertNotIn(label, page)
        self.assertIn("example-cn", page)

    def test_sync_offline_dashboard(self):
        self.seed_codex()
        write_lines(
            self.transcript,
            [
                ag(0, "USER_INPUT", PRIVATE),
                ag(1, "PLANNER_RESPONSE", MARKER + "review-cn"),
            ],
        )
        self.cli("sync")
        self.assertTrue(self.page.is_file())
        self.cli("sync")
        self.cli("dashboard")
        events = self.report()["events"]
        self.assertCountEqual([x["client"] for x in events], ["codex", "antigravity"])
        page = self.page.read_text(encoding="utf-8")
        self.assertIn("review-cn", page)
        self.assertIn("research-cn", page)
        self.assertNotIn(PRIVATE, page)
        self.assertNotIn("__USAGE_DATA__", page)


if __name__ == "__main__":
    unittest.main()
