"""Offline CLI tests for per-client, first-run and incremental compatibility checks."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().with_name("check_skill_compat.py")
DESCRIPTION = "description: 测试示例技能的兼容性。"


class CompatibilityTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        self.root = self.home / "测试 技能库"
        self.env = {
            key: value
            for key, value in os.environ.items()
            if key.upper() in {"PATH", "SYSTEMROOT", "WINDIR", "PATHEXT", "COMSPEC"}
        }
        self.env.update(
            USERPROFILE=str(self.home),
            HOME=str(self.home),
            CODEX_HOME=str(self.home / ".codex"),
            APPDATA=str(self.home / "AppData"),
            LOCALAPPDATA=str(self.home / "Local"),
            TMPDIR=str(self.home),
            TMP=str(self.home),
            TEMP=str(self.home),
            PYTHONIOENCODING="utf-8",
        )

    def install(
        self, name, *, root=None, declared=None, description=DESCRIPTION, body=""
    ):
        folder = (root or self.root) / name
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "SKILL.md").write_text(
            f"---\nname: {declared or name}\n{description}\n---\n\n# 操作指南\n\n{body}\n",
            encoding="utf-8",
        )
        return folder

    def check(self, *, client="codex", roots=(), full=False, fail=False):
        args = [
            sys.executable,
            "-B",
            "-X",
            "utf8",
            str(SCRIPT),
            "--client",
            client,
            "--json",
        ]
        for root in roots or (self.root,):
            args.extend(["--root", str(root)])
        if full:
            args.append("--full")
        result = subprocess.run(
            args,
            cwd=self.home,
            env=self.env,
            timeout=20,
            check=False,
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        details = result.stdout + result.stderr
        self.assertNotIn("Traceback", details)
        self.assertEqual(result.returncode, 1 if fail else 0, details)
        data = json.loads(result.stdout)
        for field in ("checked", "skipped", "errors", "warnings"):
            self.assertIsInstance(data[field], list)
        self.assertEqual(bool(data["errors"]), fail, details)
        return data

    def test_first_run_all_then_only_new_even_after_edits(self):
        self.install("alpha-cn")
        self.install("beta-cn")
        first = self.check()
        self.assertCountEqual(first["checked"], ["alpha-cn", "beta-cn"])
        self.assertEqual(first["skipped"], [])

        self.install("alpha-cn", description="")
        self.install("gamma-cn")
        second = self.check()
        self.assertEqual(second["checked"], ["gamma-cn"])
        self.assertCountEqual(second["skipped"], ["alpha-cn", "beta-cn"])

        self.check(full=True, fail=True)
        self.install("alpha-cn")
        full = self.check(full=True)
        self.assertCountEqual(full["checked"], ["alpha-cn", "beta-cn", "gamma-cn"])
        self.assertEqual(full["skipped"], [])

    def test_separate_clients_sharing_the_same_installation(self):
        self.install("shared-cn")
        for client in ("codex", "antigravity"):
            with self.subTest(client=client):
                self.assertEqual(self.check(client=client)["checked"], ["shared-cn"])
                repeated = self.check(client=client)
                self.assertEqual(repeated["checked"], [])
                self.assertEqual(repeated["skipped"], ["shared-cn"])

    def test_multiple_explicit_roots_override_defaults_and_multiline_descriptions(self):
        self.install("ignore-me", root=self.home / ".agents/skills", description="")
        other = self.home / "团队技能"
        self.install(
            "folded-cn",
            description="description: >-\n  核对技能目录。\n  按项目输出清单。",
        )
        self.install(
            "literal-cn",
            root=other,
            description="description: |\n  使用示例。\n  支持多行。",
        )
        report = self.check(roots=(self.root, other))
        self.assertCountEqual(report["checked"], ["folded-cn", "literal-cn"])
        self.assertEqual(report["skipped"], [])

    def assert_retried(self):
        self.assertEqual(self.check()["checked"], ["retry-cn"])
        self.assertEqual(self.check()["skipped"], ["retry-cn"])

    def test_retry_name_mismatch(self):
        self.install("retry-cn", declared="other-cn")
        self.check(fail=True)
        self.install("retry-cn")
        self.assert_retried()

    def test_retry_missing_description(self):
        self.install("retry-cn", description="")
        self.check(fail=True)
        self.install("retry-cn")
        self.assert_retried()

    def test_retry_missing_relative_file_even_when_manifest_is_unchanged(self):
        folder = self.install("retry-cn", body="[示例](references/example.md)")
        self.check(fail=True)
        (folder / "references").mkdir()
        (folder / "references/example.md").write_text("示例", encoding="utf-8")
        self.assert_retried()


if __name__ == "__main__":
    unittest.main()
