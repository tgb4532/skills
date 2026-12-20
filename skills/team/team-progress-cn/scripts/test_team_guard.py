"""End-to-end tests with a disposable Git repository and a local bare remote."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

GUARD = Path(__file__).resolve().with_name("team_guard.py")
BRANCH = "feat/demo"
FOLDER = "art/dev_only/viewer/"
POLICY = "tools/team_policy.json"
PROFILE = "docs/progress/m4.json"


class GuardTest(unittest.TestCase):
    def run_cmd(self, *args, ok=True):
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", PYTHONIOENCODING="utf8")
        p = subprocess.run(args, cwd=self.root, env=env, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, encoding="utf8", errors="replace")
        self.assertEqual(p.returncode == 0, ok, f"{args}\n{p.stdout}")
        return p.stdout

    def git(self, *args, ok=True):
        return self.run_cmd("git", *args, ok=ok)

    def guard(self, *args, ok=True):
        return self.run_cmd(sys.executable, "-B", "-X", "utf8", GUARD, *args, ok=ok)

    def write(self, path, content):
        f = self.root / path
        f.parent.mkdir(exist_ok=True, parents=True)
        f.write_text(content if isinstance(content, str) else json.dumps(content), encoding="utf8")

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="team guard ")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "work"
        self.root.mkdir()
        self.git("init", "-q", "-b", "develop")
        self.git("config", "user.name", "local test")
        self.git("config", "user.email", "local@example.invalid")
        self.git("init", "-q", "--bare", "../remote.git")
        self.git("remote", "add", "origin", "../remote.git")
        self.write(POLICY, {"base": "develop", "remote": "origin", "release": "main",
                            "members": {BRANCH: {"id": "m4", "allow": ["art/", "show.tscn"], "module": "art"}},
                            "legacy": "tools/old.json"})
        self.write("docs/public.md", "shared")
        self.write(PROFILE, {"name": "Art", "id": "m4", "branch": BRANCH, "tasks": []})
        self.write("main.gd", "normal\npress G\n")
        self.write("tools/old.json", {"legacy/g": {"purpose": "旧入口", "edits": [
            {"path": "main.gd", "old": "press G\n", "new": ""}]}})
        self.git("add", ".")
        self.git("commit", "-qm", "base")
        self.git("push", "-q", "origin", "develop")
        self.guard("install")
        self.git("switch", "-qc", BRANCH)

    def test_staged_only_then_reject_unowned_rename_and_push(self):
        self.write("art/docs/交接单.md", "ok")
        self.write("docs/public.md", "not staged")
        self.git("add", "art")
        self.git("commit", "-qm", "owned")
        self.git("push", "origin", BRANCH)
        self.git("restore", "docs/public.md")
        self.git("mv", "docs/public.md", "art/copied")
        self.write(POLICY, {})
        self.assertIn("docs/public.md", self.git("commit", "-qm", "bad", ok=False))
        self.git("commit", "--no-verify", "-qm", "bad")
        self.assertIn("docs/public.md", self.git("push", "origin", BRANCH, ok=False))
        self.git("push", "origin", "HEAD:develop", ok=False)
        self.git("restore", POLICY)
        self.git("switch", "develop")
        self.git("merge", "--no-ff", "--no-edit", BRANCH)
        self.assertIn("docs/public.md", self.git("push", "origin", "develop", ok=False))

    def test_paths_and_untrusted_branch(self):
        for name in ("artwork/file", "docs/周报.md", "docs/progress/m2.json", "PROGRESS.md",
                     "art/docs/阶段3进度报告.md", "show.tscn.bak", "art/new.md"):
            self.write(name, "x")
        self.git("add", ".")
        msg = self.guard("staged", ok=False)
        for name in ("artwork/file", "周报", "m2.json", "PROGRESS.md", "阶段3进度报告", "show.tscn.bak", "art/new.md"):
            self.assertIn(name, msg)
        self.guard("check", "--branch", "feat/unknown", ok=False)
        self.guard("check", "--branch", BRANCH, "--base", "missing", ok=False)
        self.guard("check", "--branch", BRANCH, "--target", "main", ok=False)

    def test_profile_validation(self):
        profile = {"name": "Art", "id": "m4", "branch": BRANCH,
                   "tasks": [{"id": "T", "title": "Art", "status": "blocked"}]}
        for field, expected in [({}, "blocked_by"), ({"blocked_by": "QA", "evidence": "见 docs/旧报告.md"}, "旧报告")]:
            profile["tasks"][0].update(field)
            self.write(PROFILE, profile)
            self.git("add", PROFILE)
            self.assertIn(expected, self.guard("staged", ok=False))
        profile["tasks"][0]["evidence"] = "见 docs/public.md"
        self.write(PROFILE, profile)
        self.git("add", PROFILE)
        self.guard("staged")
        self.git("rm", "-f", PROFILE)
        self.guard("staged", ok=False)

    def test_demo_lifecycle(self):
        self.write(FOLDER + "view.tscn", 'path="res://' + FOLDER + 'view.tscn"')
        self.git("add", ".")
        self.assertIn("manifest", self.guard("staged", ok=False))
        for entry in ("../other", "absent.tscn", "view.tscn"):
            self.write(FOLDER + "manifest.json", {"purpose": "演示", "entry": entry})
            self.git("add", ".")
            self.guard("staged", ok=entry == "view.tscn")
        self.write("art/prod.gd", "res://" + FOLDER + "view.tscn")
        self.git("add", ".")
        self.assertIn("prod.gd", self.guard("staged", ok=False))
        self.write("art/prod.gd", "permanent")
        self.git("add", ".")
        self.git("commit", "-qm", "demo")
        self.assertIn("m4/viewer", self.guard("list"))
        args = ("cleanup", "m4/viewer")
        flags = ("--accepted", "--apply")
        self.guard(*args, *flags, ok=False)
        self.git("switch", "develop")
        self.git("merge", "--no-ff", "--no-edit", BRANCH)
        self.git("push", "origin", "develop")
        self.guard(*args)
        self.guard(*args, "--apply", ok=False)
        self.guard("cleanup", "m4/../viewer", *flags, ok=False)
        self.write(FOLDER + "local", "do not delete")
        self.guard(*args, *flags, ok=False)
        (self.root / FOLDER / "local").unlink()
        self.write("main.gd", "res://" + FOLDER + "view.tscn")
        self.guard(*args, *flags, ok=False)
        self.git("restore", "main.gd")
        self.assertTrue((self.root / FOLDER / "view.tscn").exists())
        self.guard(*args, *flags)
        self.assertFalse((self.root / FOLDER / "view.tscn").exists())
        self.assertEqual((self.root / "art/prod.gd").read_text(), "permanent")

    def enable_playtests(self, bridge=False):
        self.git("switch", "develop")
        policy = json.loads((self.root / POLICY).read_text("utf8"))
        policy["godot_playtests"] = {"exempt": ["art/verify.py"]}
        owner = policy["members"][BRANCH]
        owner["game_entries"] = [] if bridge else ["show.tscn"]
        if bridge:
            owner["bridge"] = {"path": "shared/bridge.gd", "sources": ["art/"], "methods": ["run"]}
            self.write("shared/bridge.gd", "extends RefCounted\nstatic func run(): return true\n")
        self.write(POLICY, policy)
        self.write("show.tscn", '[gd_scene format=3]\n[node name="Game" type="Node3D"]\n')
        self.git("add", ".")
        self.git("commit", "-qm", "trusted game policy")
        self.git("push", "origin", "develop")
        self.guard("install")
        self.git("switch", BRANCH)
        self.git("merge", "--ff-only", "develop")

    def playable(self, entry="preview.tscn"):
        return {"purpose": "测移动", "entry": entry, "covers": ["art/move.py"],
                "steps": "朝门走一步", "expected": "门打开", "retry": "退出后重新进入"}

    def demo_scene(self):
        self.write(FOLDER + "manifest.json", self.playable())
        self.write(FOLDER + "main.gd", 'extends Node3D\nconst API = preload("res://shared/bridge.gd")\n'
                   'func _input(e):\n    if e.is_action_pressed("ui_accept"):\n        $Door.visible = not API.run()\n')
        self.write(FOLDER + "preview.tscn", (
            '[gd_scene format=3]\n[ext_resource type="Script" path="res://' + FOLDER + 'main.gd" id="1"]\n'
            '[node name="Room" type="Node3D"]\nscript = ExtResource("1")\n'
            '[node name="Door" type="MeshInstance3D" parent="."]\n'))

    def test_playtest_commit_push_and_review(self):
        self.enable_playtests(bridge=True)
        self.write("art/move.py", "speed=8")
        self.git("add", ".")
        self.assertIn("待补实机场景", self.git("commit", "-qm", "code only", ok=False))
        self.demo_scene()  # Worktree-only scene cannot satisfy a staged change.
        self.assertIn("art/move.py", self.guard("staged", ok=False))
        self.git("commit", "-qm", "bypass", "--no-verify")
        self.assertIn("待补实机场景", self.git("push", "origin", BRANCH, ok=False))
        self.guard("check", "--branch", BRANCH, ok=False)
        self.git("add", ".")
        self.git("commit", "-qm", "attach the playable scene")
        self.guard("check", "--branch", BRANCH)
        self.git("push", "origin", BRANCH)
        self.git("switch", "develop")
        self.git("merge", "--no-ff", "--no-edit", BRANCH)
        self.git("push", "origin", "develop")
        self.guard("cleanup", "m4/viewer", "--accepted", "--apply")
        self.assertTrue((self.root / "art/move.py").is_file())

    def test_playtest_rejects_script_panel_missing_dependency_and_fake_bridge(self):
        self.enable_playtests(bridge=True)
        self.write("art/move.py", "speed=8")
        self.demo_scene()
        scene = FOLDER + "preview.tscn"
        valid = (self.root / scene).read_text("utf8")
        for text in ("", '[gd_scene format=3]\n[node name="Empty" type="Node3D"]\n',
                     valid.replace("MeshInstance3D", "Button").replace("Node3D", "Control"),
                     valid.replace("main.gd", "missing.gd")):
            self.write(scene, text)
            self.git("add", ".")
            self.guard("staged", ok=False)
        self.write(scene, valid)
        for field, value in (("entry", "main.gd"), ("steps", " "), ("retry", ""), ("expected", ""),
                             ("covers", ["art/*"]), ("covers", ["art/other.py"]), ("covers", [])):
            self.write(FOLDER + "manifest.json", dict(self.playable(), **{field: value}))
            self.git("add", ".")
            self.guard("staged", ok=False)
        self.demo_scene()
        self.write(FOLDER + "main.gd", '# preload("res://shared/bridge.gd")\nextends Node3D\n')
        self.git("add", ".")
        self.assertIn("正式桥接", self.guard("staged", ok=False))
        self.write(FOLDER + "main.gd", 'extends Node3D\nconst API = preload("res://shared/bridge.gd")\n')
        self.git("add", ".")
        self.assertIn("正式桥接", self.guard("staged", ok=False))
        self.demo_scene()
        self.write("art/.gdignore", "")
        self.git("add", ".")
        self.assertIn("忽略", self.guard("staged", ok=False))

    def test_playtest_main_route_and_exempt_changes(self):
        self.enable_playtests()
        self.write("art/verify.py", "assert True")
        self.write("art/docs/参数.md", "尺寸")
        profile = json.loads((self.root / PROFILE).read_text("utf8"))
        profile["next_focus"] = "实机复验"
        self.write(PROFILE, profile)
        self.git("add", ".")
        self.git("commit", "-qm", "tests, documentation and progress only")
        self.write("art/move.py", "speed=1")
        profile["playtests"] = [self.playable("not-approved.tscn")]
        self.write(PROFILE, profile)
        self.git("add", ".")
        self.assertIn("未核准", self.guard("staged", ok=False))
        profile["playtests"] = [self.playable("show.tscn")]
        self.write(PROFILE, profile)
        self.git("add", ".")
        self.guard("staged")
        self.write("art/other.py", "x=0")
        self.git("add", ".")
        self.assertIn("art/other.py", self.guard("staged", ok=False))
        profile["playtests"][0]["covers"].append("art/other.py")
        self.write(PROFILE, profile)
        self.git("add", ".")
        self.git("commit", "-qm", "use game route")
        self.guard("check", "--branch", BRANCH)

    def test_legacy_and_install(self):
        self.git("switch", "develop")
        self.guard("install")
        args = ("cleanup", "legacy/g")
        self.guard(*args)
        self.assertIn("press G", (self.root / "main.gd").read_text())
        self.write("main.gd", "changed")
        self.guard(*args, "--accepted", "--apply", ok=False)
        self.git("restore", "main.gd")
        self.guard(*args, "--accepted", "--apply")
        self.assertEqual((self.root / "main.gd").read_text(), "normal\n")
        self.assertNotIn("legacy/g", self.guard("list"))
        self.write(".git/hooks/pre-push", "custom")
        self.guard("install", ok=False)
        self.assertEqual((self.root / ".git/hooks/pre-push").read_text(), "custom")


if __name__ == "__main__":
    unittest.main()
