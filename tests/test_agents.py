"""Only synthetic user profiles, CLI names and project instructions."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / "scripts"))
import agents
import workspace as ws


class Agents(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        base = Path(temp.name).resolve()
        self.home, self.root, self.tools = base / "Профіль", base / "Код", base / "bin"
        for path in (self.home, self.root, self.tools):
            path.mkdir()
        self.env = {key: os.environ[key] for key in ("SYSTEMROOT", "WINDIR") if key in os.environ}
        self.env.update(HOME=str(self.home), USERPROFILE=str(self.home), PATH=str(self.tools))
        # A Windows putenv round trip can erase legitimate empty settings.
        env = patch.object(os, "environ", self.env.copy())
        env.start()
        self.addCleanup(env.stop)
        self.assertEqual(Path.home(), self.home)
        self.shared = self.home / ".agents/skills/loomix-harness"
        self.legacy = self.shared.with_name("loom-lite")
        self.claude = self.home / ".claude/skills/loomix-harness"
        self.store = self.home / ".loom-lite-installs"
        self.parser = argparse.ArgumentParser()
        agents.register(self.parser.add_subparsers(dest="command", required=True))

    def bundle(self):
        """Small versioned payload to exercise failures independently of the actual release."""
        folder = self.root.parent / "Довірена збірка"
        names = {"SKILL.md", "scripts/loom.py", "references/agents.md"}
        for name in names:
            path = folder / name
            path.parent.mkdir(exist_ok=True, parents=True)
            path.write_bytes(b"one")
        for change in (patch.object(agents, "FILES", names), patch.object(ws, "HOME", folder)):
            change.start()
            self.addCleanup(change.stop)
        return folder / "SKILL.md"

    def run_agents(self, *args):
        return agents.command(self.root, self.parser.parse_args(["agents", *args]))

    def legacy_install(self):
        """Reproduce the old stamp and a release lacking the new files."""
        self.legacy.mkdir(parents=True)
        files = {"SKILL.md": b"legacy", "scripts/loom.py": b"pass"}
        for name, data in files.items():
            path = self.legacy / name
            path.parent.mkdir(exist_ok=True)
            path.write_bytes(data)
        package = ws.digest({k: hashlib.sha256(v).hexdigest() for k, v in files.items()})
        stamp = dict(group="shared", previous=None, nonce="1" * 32, package=package)
        key = ws.digest(stamp)
        ws.save(self.legacy, ".loom-lite-install.json", dict(stamp, id=key))
        return key

    def executable(self, name):
        path = self.tools / (name + (".cmd" if os.name == "nt" else ""))
        path.write_bytes(b"exit 66")
        path.chmod(0o700)

    def test_host_no_commands_no_user_values(self):
        for name in ("codex", "gemini", "orca", "opencode", "agy", "adb"):
            self.executable(name)
        with (
            patch.object(sys, "platform", "linux"),
            patch.object(subprocess, "Popen", side_effect=AssertionError),
            patch.dict(
                os.environ, CLAUDECODE="private", ORCA_API_KEY="secret", GEMINI_API_KEY="secret"
            ),
        ):
            result = agents.command(self.root, self.parser.parse_args(["host"]))
            self.assertEqual(
                set(result["detected"]), {"codex", "claude", "gemini", "antigravity", "opencode"}
            )
            self.assertTrue(result["agents"]["orca"]["cli"])
            self.assertTrue(result["tools"]["adb"])
            self.assertFalse(result["tools"]["xcodebuild"])
            self.assertTrue(result["capabilities"]["sqlite"])
            self.assertNotRegex(json.dumps(result), "private|secret|" + self.tools.parent.name)
            with patch.dict(os.environ, ORCA_WORKTREE_PATH="private"):
                self.assertIn("orca", agents.host()["detected"])
            self.executable("orca-ide")
            self.assertIn("orca", agents.host()["detected"])
        self.assertFalse(list(self.home.iterdir()))
        self.assertFalse(list(self.root.iterdir()))

    def test_platform_capabilities(self):
        for native, expected in (
            ("win32", "windows"),
            ("darwin", "macos"),
            ("linux", "linux"),
            ("android", "android"),
        ):
            with patch.object(sys, "platform", native), patch.dict(sys.modules, sqlite3=None):
                result = agents.host()
                self.assertEqual(result["platform"], expected)
                self.assertFalse(result["capabilities"]["sqlite"])
                if expected == "android":
                    self.assertFalse(result["capabilities"]["subprocess"])
        with patch.object(sys, "platform", "linux"):
            with patch.dict(os.environ, PREFIX="/data/data/com.termux/files/usr"):
                result = agents.host()
                self.assertEqual(result["platform"], "android")
                self.assertTrue(result["termux"])
            with patch.dict(os.environ, WSL_DISTRO_NAME="private"):
                self.assertTrue(agents.host()["wsl"])

    def test_orca_named_shim_and_ambiguous_windows_executable(self):
        with patch.object(sys, "platform", "win32"):
            exe = self.tools / "orca.exe"
            exe.touch()
            exe.chmod(0o700)
            self.assertNotIn("orca", agents.host()["detected"])
            shim = self.tools / "orca.cmd"
            shim.touch()
            shim.chmod(0o700)
            self.assertIn("orca", agents.host()["detected"])

    def test_discovery_and_selection(self):
        self.bundle()
        self.assertEqual(self.run_agents()["destinations"], {})
        with self.assertRaises(ValueError):
            self.run_agents("--apply")
        self.executable("gemini")
        self.executable("codex")
        self.executable("claude")
        dry = self.run_agents()
        self.assertEqual(set(dry["destinations"]), {"shared", "claude"})
        self.assertFalse(list(self.home.iterdir()))
        result = self.run_agents(
            "--agent",
            "orca",
            "--agent",
            "codex",
            "--agent",
            "gemini",
            "--agent",
            "codex",
            "--apply",
        )
        self.assertEqual(result["destinations"]["shared"]["agents"], ["codex", "gemini", "orca"])
        self.assertTrue((self.shared / "SKILL.md").is_file())
        self.assertFalse(self.claude.exists())
        self.run_agents("--apply")
        self.assertTrue((self.claude / "SKILL.md").is_file())
        self.assertFalse(self.run_agents("--apply")["applied"])
        self.assertFalse(list(self.root.iterdir()))

    def test_real_cli_and_portable_payload(self):
        def cli(script, *args, entry="loomix.py"):
            command = [
                sys.executable,
                "-I",
                "-B",
                "-X",
                "utf8",
                str(script / "scripts" / entry),
                "--root",
                str(self.root),
                *args,
            ]
            result = subprocess.run(
                command, env=self.env, capture_output=True, timeout=30, check=False
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            return json.loads(result.stdout)

        self.assertIn("capabilities", cli(BASE, "host"))
        selection = ("agents", "--agent", "antigravity", "--agent", "opencode")
        self.assertFalse(cli(BASE, *selection)["applied"])
        self.assertFalse(list(self.home.iterdir()))
        self.assertTrue(cli(BASE, *selection, "--apply")["applied"])
        (self.root / "pack").mkdir()
        (self.root / "pack/SKILL.md").write_bytes(b"Keep the title.")
        (self.root / "page.html").write_bytes(
            b'<html lang="en"><title>Test</title><meta name="description" content="Page">'
            b'<link rel="canonical" href="/"><h1>Guide</h1><p>Text</p>'
            b'<a href="/more">Link</a></html>'
        )
        for folder in (".gemini/config/skills/loomix-harness", ".config/opencode/skills/loomix-harness"):
            installed = self.home / folder
            for name in (
                "scripts/loomix.py", "scripts/model_policy.py", "scripts/spend.py",
                "scripts/harness.py", "scripts/escort.py", "references/budgets.md",
                "scripts/parallel.py", "references/teams.md",
                "scripts/precision.py", "references/precision.md", "tutorial/precision/card.py",
                "tutorial/precision/policy.json", "tutorial/precision/render.py",
                "tutorial/precision/tests/test_card.py",
                "scripts/impact.py", "scripts/performance.py", "references/impact.md",
                "references/performance.md", "examples/impact.json", "examples/impact-code.json",
                "examples/performance-baseline.json", "examples/performance-loomix.json",
                "examples/trials.json", "examples/assurance.json", "examples/architecture.json",
                "examples/capacity.json", "references/refactor.md", "references/security.md",
                "scripts/assurance.py", "scripts/escalation.py", "scripts/trials.py",
                "references/models.md", "GUIDE.html", "examples/routing.json",
            ):
                self.assertEqual((installed / name).read_bytes(), (BASE / name).read_bytes())
            self.assertFalse(cli(installed, "actions")["paid"])
            for item in ("outliers.json", "retention.csv", "retention.srt", "chapters.txt", "dependencies.json"):
                (self.root / item).write_bytes((installed / "examples" / item).read_bytes())
            self.assertIn("ranked", cli(installed, "outliers", "--input", "outliers.json"))
            self.assertEqual(cli(installed, "retention", "--input", "retention.csv", "--duration", "60",
                                 "--transcript", "retention.srt", "--axis", "seconds", "--unit", "percent")
                             ["intro_30s"]["delta_pp"], -28)
            self.assertFalse(cli(installed, "timeline", "--input", "chapters.txt", "--duration", "60")["attention"])
            impact = cli(installed, "incremental", "--input", "dependencies.json", "--explain", "telegram")
            self.assertEqual(list(impact["units"]), ["telegram"])
            self.assertFalse(impact["admission"])
            self.assertEqual(cli(installed, "parallel")["local"], "inspect-scope")
            self.assertEqual(cli(installed, "intake", "pack")["skills"], 1)
            self.assertFalse(cli(installed, "prose", "pack/SKILL.md")["attention"])
            selected = cli(installed, "route", "proofread", "--read")
            self.assertEqual(selected["use"], ["writing"])
            self.assertIn("verify meaning", selected["guides"]["writing"])
            selected = cli(installed, "route", "pricing", "art-direction", "video", "challenge",
                           "browser", "--read")
            self.assertEqual(set(selected["guides"]), {"market", "direction", "video", "decisions", "browser"})
            (self.root / "schedule.json").write_bytes((installed / "examples/bills.json").read_bytes())
            self.assertEqual(cli(installed, "bills", "--input", "schedule.json")["rows"][4]["total"], "1205")
            self.assertFalse(
                cli(installed, "presence", "--html", "page.html", "--url", "https://example.org")[
                    "attention"
                ]
            )
            self.assertFalse((self.root / ".loom").exists())
            self.assertEqual(cli(BASE, "host"), cli(installed, "host"))
            self.assertEqual(cli(installed, "host", entry="loom.py"), cli(installed, "host"))
            self.assertFalse(cli(installed, *selection, "--apply")["applied"])
            self.assertFalse((installed / ".git").exists())
            self.assertFalse((installed / "tests").exists())
            self.assertIn("agents", cli(installed, "host"))
            with patch.object(ws, "HOME", installed):
                identity = ws.engine()
            self.assertEqual(identity, ws.engine())

    def test_state_sequence_and_rollback(self):
        source = self.bundle()
        options = ("--agent", "codex")
        (source.parent / ".env").write_text("confidential")
        (source.parent / "private.md").write_text("confidential")
        (self.root / "SKILL.md").write_text("untrusted")
        first = self.run_agents(*options, "--apply")
        self.assertNotIn("confidential", json.dumps(first))
        self.assertFalse((self.shared / ".env").exists())
        self.assertFalse((self.shared / "private.md").exists())
        self.assertEqual((self.shared / "SKILL.md").read_bytes(), b"one")
        for generation in range(2, 12):
            source.write_text(str(generation))
            self.assertEqual(
                self.run_agents(*options)["destinations"]["shared"]["action"], "update"
            )
            self.run_agents(*options, "--apply")
            self.assertFalse(self.run_agents(*options, "--apply")["applied"])
        for generation in reversed(range(2, 12)):
            dry = self.run_agents(*options, "--rollback")
            self.assertEqual(dry["destinations"]["shared"]["action"], "restore")
            self.assertEqual((self.shared / "SKILL.md").read_text(), str(generation))
            self.run_agents(*options, "--rollback", "--apply")
        self.assertEqual((self.shared / "SKILL.md").read_text(), "one")
        self.assertEqual(
            self.run_agents(*options, "--rollback")["destinations"]["shared"]["action"],
            "deactivate",
        )
        self.run_agents(*options, "--rollback", "--apply")
        self.assertFalse(self.shared.exists())
        with self.assertRaises(ValueError):
            self.run_agents(*options, "--rollback", "--apply")

    def test_legacy_migration_and_rollback_preserve_path_and_bytes(self):
        self.bundle()
        key = self.legacy_install()
        original = (self.legacy / agents.STAMP).read_bytes()
        options = ("--agent", "codex")
        dry = self.run_agents(*options)["destinations"]["shared"]
        self.assertEqual(dry["action"], "update")
        self.assertEqual(dry["from_path"], "~/.agents/skills/loom-lite")
        self.assertEqual(dry["path"], "~/.agents/skills/loomix-harness")
        self.assertFalse(self.shared.exists())
        self.assertFalse(self.store.exists())
        self.run_agents(*options, "--apply")
        self.assertFalse(self.legacy.exists())
        self.assertEqual((self.shared / "SKILL.md").read_bytes(), b"one")
        self.assertEqual((self.store / key / agents.STAMP).read_bytes(), original)
        self.assertFalse(self.run_agents(*options, "--apply")["applied"])
        undo = self.run_agents(*options, "--rollback")["destinations"]["shared"]
        self.assertEqual(undo["path"], dry["from_path"])
        self.assertEqual(undo["from_path"], dry["path"])
        self.run_agents(*options, "--rollback", "--apply")
        self.assertFalse(self.shared.exists())
        self.assertEqual((self.legacy / agents.STAMP).read_bytes(), original)
        self.assertEqual((self.legacy / "SKILL.md").read_bytes(), b"legacy")
        self.run_agents(*options, "--rollback", "--apply")
        self.assertFalse(self.legacy.exists())
        self.assertFalse(self.shared.exists())

    def test_refuse_modified_legacy_or_dual_installation(self):
        self.bundle()
        self.legacy_install()
        extra = self.legacy / "notes.md"
        extra.write_bytes(b"private")
        for args in ((), ("--apply",)):
            with self.assertRaises(ValueError):
                self.run_agents("--agent", "codex", "--agent", "claude", *args)
            self.assertEqual(extra.read_bytes(), b"private")
            self.assertFalse(self.shared.exists())
            self.assertFalse(self.claude.exists())
        extra.unlink()
        self.shared.mkdir()
        for args in ((), ("--apply",), ("--rollback", "--apply")):
            with self.assertRaises(ValueError):
                self.run_agents("--agent", "codex", *args)
            self.assertEqual((self.legacy / "SKILL.md").read_bytes(), b"legacy")
            self.assertFalse(list(self.shared.iterdir()))

    def test_migration_recovery_after_each_rename(self):
        self.bundle()
        self.legacy_install()
        options = ("--agent", "codex", "--apply")
        move = agents._move
        for restoring in (False, True):
            if restoring:
                self.run_agents(*options)
                options += ("--rollback",)
            active, other = (self.shared, self.legacy) if restoring else (self.legacy, self.shared)
            original = (active / agents.STAMP).read_bytes()
            for index in (1, 2):
                calls = []

                def interrupt(*step, index=index, calls=calls):
                    calls.append(step)
                    move(*step)
                    if len(calls) == index:
                        raise OSError()

                with (
                    patch.object(agents, "_move", side_effect=interrupt),
                    patch.object(agents, "_recover", side_effect=RuntimeError),
                    self.assertRaises(RuntimeError),
                ):
                    self.run_agents(*options)
                self.assertFalse(self.run_agents("--recover")["applied"])
                self.assertTrue(self.run_agents("--recover", "--apply")["applied"])
                self.assertEqual((active / agents.STAMP).read_bytes(), original)
                self.assertFalse(other.exists())
                self.assertFalse((self.store / agents.PENDING).exists())

    def test_recover_interrupted_legacy_deactivation(self):
        from journal import check_private

        key = self.legacy_install()
        check_private(self.store, True, create=True)
        ws.save(self.store, agents.PENDING, {"shared": [key, None]})
        self.legacy.rename(self.store / key)
        self.assertFalse(self.run_agents("--recover")["applied"])
        self.assertTrue(self.run_agents("--recover", "--apply")["applied"])
        self.assertEqual((self.legacy / "SKILL.md").read_bytes(), b"legacy")
        self.assertFalse(self.shared.exists())

    def test_retired_file_upgrade_and_rollback(self):
        self.bundle()
        options = ("--agent", "codex", "--apply")
        self.run_agents(*options)
        retired = "references/agents.md"
        fingerprint = ws.checksum(self.shared / retired)
        (ws.HOME / retired).unlink()
        with patch.object(agents, "FILES", agents.FILES - {retired}):
            with self.assertRaises(ValueError):
                self.run_agents(*options)
            with patch.object(agents, "RETIRED", {fingerprint}):
                self.run_agents(*options)
                self.assertFalse((self.shared / retired).exists())
                self.run_agents(*options, "--rollback")
                self.assertEqual(ws.checksum(self.shared / retired), fingerprint)

    def test_protect_foreign_and_modified_installations(self):
        source = self.bundle()
        options = ("--agent", "codex", "--apply")
        self.shared.mkdir(parents=True)
        with self.assertRaises(ValueError):
            self.run_agents("--agent", "claude", *options)
        self.assertFalse(self.claude.exists())
        self.shared.rmdir()
        self.run_agents(*options)
        source.write_bytes(b"new")
        for name in ("SKILL.md", ".env", "untracked.txt", agents.STAMP):
            path = self.shared / name
            saved = path.read_bytes() if path.is_file() else None
            path.write_bytes(b"private")
            with self.assertRaises(ValueError):
                self.run_agents(*options)
            self.assertEqual(path.read_bytes(), b"private")
            if saved is not None:
                path.write_bytes(saved)
            else:
                path.unlink()
        self.run_agents(*options)
        marker = self.shared / agents.STAMP
        data = json.loads(marker.read_bytes())
        archive = self.store / data["previous"]
        (archive / "SKILL.md").write_bytes(b"changed")
        with self.assertRaises(ValueError):
            self.run_agents(*options, "--rollback")
        data["previous"] = None
        marker.write_text(json.dumps(data))
        with self.assertRaises(ValueError):
            self.run_agents(*options, "--rollback")
        self.assertEqual((self.shared / "SKILL.md").read_bytes(), b"new")

    def test_a_folder_opened_in_finder_can_still_be_updated(self):
        source = self.bundle()
        options = ("--agent", "codex", "--apply")
        self.run_agents(*options)
        view = self.shared / "scripts/.DS_Store"
        view.write_bytes(b"own file")
        source.write_bytes(b"new")
        with self.assertRaisesRegex(ValueError, "scripts/.DS_Store"):
            self.run_agents(*options)
        view.write_bytes(b"\0\0\0\1Bud1" + bytes(8))
        self.run_agents(*options)
        self.assertEqual((self.shared / "SKILL.md").read_bytes(), b"new")
        self.run_agents(*options, "--rollback")
        self.assertEqual((self.shared / "SKILL.md").read_bytes(), b"one")

    def test_links_and_unknown_package_files(self):
        source = self.bundle()
        other = source.parent / "scripts/private.py"
        other.write_bytes(b"private")
        options = ("--agent", "claude", "--apply")
        with self.assertRaises(ValueError):
            self.run_agents(*options)
        other.unlink()
        os.link(source, other.with_suffix(".txt"))
        with self.assertRaises(ValueError):
            self.run_agents(*options)
        other.with_suffix(".txt").unlink()
        if os.name == "nt":
            # A directory junction needs no developer-mode privilege.
            cmd = Path(os.environ["SYSTEMROOT"]) / "System32/cmd.exe"
            subprocess.run(
                [str(cmd), "/d", "/c", "mklink", "/J", ".claude", str(self.root)],
                cwd=self.home,
                check=True,
                capture_output=True,
                timeout=10,
            )
        else:
            (self.home / ".claude").symlink_to(self.root, target_is_directory=True)
        with self.assertRaises(ValueError):
            self.run_agents(*options)
        self.assertFalse(list(self.root.iterdir()))

    def test_reject_changed_managed_source(self):
        self.bundle()
        self.run_agents("--agent", "claude", "--apply")
        (self.claude / "SKILL.md").write_bytes(b"edited")
        with patch.object(ws, "HOME", self.claude), self.assertRaises(ValueError):
            self.run_agents("--agent", "gemini", "--apply")
        self.assertFalse(self.shared.exists())

    def test_transaction_compensates_each_boundary(self):
        source = self.bundle()
        args = ("--agent", "claude", "--agent", "gemini", "--apply")
        self.run_agents(*args)
        source.write_bytes(b"two")
        move = agents._move
        for index in range(4):
            calls = []

            def interrupt(*step, calls=calls, index=index):
                calls.append(step)
                move(*step)
                if len(calls) == index + 1:
                    raise OSError()

            with patch.object(agents, "_move", side_effect=interrupt), self.assertRaises(OSError):
                self.run_agents(*args)
            for active in (self.claude, self.shared):
                self.assertEqual((active / "SKILL.md").read_bytes(), b"one")
            self.assertFalse((self.store / agents.PENDING).exists())
        self.run_agents(*args)
        with ws.file_lock(self.store / "install.lock"), self.assertRaises(ValueError):
            self.run_agents(*args, "--rollback")
        self.assertEqual((self.claude / "SKILL.md").read_bytes(), b"two")

    def test_interrupted_process_recovery(self):
        source = self.bundle()
        args = ("--agent", "claude", "--agent", "opencode", "--apply")
        self.run_agents(*args)
        source.write_bytes(b"two")
        move = agents._move

        def interrupt(*step):
            move(*step)
            if step[2] == "opencode":
                raise OSError()

        with (
            patch.object(agents, "_move", side_effect=interrupt),
            patch.object(agents, "_recover", side_effect=RuntimeError),
            self.assertRaises(RuntimeError),
        ):
            self.run_agents(*args)
        self.assertEqual((self.claude / "SKILL.md").read_bytes(), b"two")
        pending = self.store / agents.PENDING
        saved = pending.read_bytes()
        with self.assertRaises(ValueError):
            self.run_agents(*args)
        pending.write_bytes(b'{"claude": ["../../escape", null]}')
        with self.assertRaises(ValueError):
            self.run_agents("--recover", "--apply")
        pending.write_bytes(saved)
        self.assertFalse(self.run_agents("--recover")["applied"])
        self.assertTrue(pending.is_file())
        self.assertTrue(self.run_agents("--recover", "--apply")["applied"])
        self.assertFalse(pending.exists())
        for active in (self.claude, self.home / ".config/opencode/skills/loomix-harness"):
            self.assertEqual((active / "SKILL.md").read_bytes(), b"one")

    def test_project_rules_preserve_bytes_and_override(self):
        primary = self.root / "AGENTS.override.md"
        primary.write_bytes(b"override")
        local = self.root / "CLAUDE.md"
        before = "\ufeffПравила користувача\r\n".encode()
        local.write_bytes(before)
        ws.init(self.root, [], "Код", None)
        original = primary.read_bytes()
        lock = (self.root / ws.LOCK).read_bytes()
        args = (
            "--bind",
            "--agent",
            "claude",
            "--agent",
            "antigravity",
            "--agent",
            "gemini",
            "--agent",
            "codex",
            "--agent",
            "opencode",
        )
        dry = self.run_agents(*args)
        self.assertEqual(dry["changed"], ["AGENTS.md", "CLAUDE.md", "GEMINI.md"])
        self.assertEqual(local.read_bytes(), before)
        self.assertFalse((self.root / ".loom/local").exists())
        self.run_agents(*args, "--apply")
        self.assertEqual(primary.read_bytes(), original)
        self.assertTrue(local.read_bytes().startswith(before))
        self.assertNotIn(b"\n", local.read_bytes().replace(b"\r\n", b""))
        for name in dry["changed"]:
            self.assertIn(b"AGENTS.override.md", (self.root / name).read_bytes())
        self.assertIn(b"Decide whether acceptance", local.read_bytes())
        self.assertFalse(self.run_agents(*args, "--apply")["applied"])
        prior = local.read_bytes().replace(b"Decide whether acceptance applies first. Only for applicable work check", b"Before editing, check")
        local.write_bytes(prior)
        self.assertFalse(self.run_agents(*args, "--apply")["applied"])
        self.assertEqual(local.read_bytes(), prior)
        self.assertEqual((self.root / ws.LOCK).read_bytes(), lock)
        with self.assertRaises(ValueError):
            ws.plan(self.root)
        self.assertFalse(list(self.home.iterdir()))
        with self.assertRaises(ValueError):
            self.run_agents("--agent", "orca", "--bind")
        (self.root / agents.flow.TASK).write_bytes(b"{}")
        with self.assertRaises(ValueError):
            self.run_agents(*args, "--apply")

    def test_rule_conflicts_and_failure(self):
        ws.init(self.root, [], "Код", None)
        args = ("--agent", "gemini", "--agent", "claude", "--bind", "--apply")
        local = self.root / "CLAUDE.md"
        local.write_bytes(b"keep")
        other = self.root / "GEMINI.md"
        for malformed in (b"<!-- loom-lite:agent-end -->", b"\0", b"\xff"):
            other.write_bytes(malformed)
            with self.assertRaises(ValueError):
                self.run_agents(*args)
            self.assertEqual(local.read_bytes(), b"keep")
        other.unlink()
        os.link(local, other)
        with self.assertRaises(ValueError):
            self.run_agents(*args)
        other.unlink()
        original = ws.replace

        def fail(root, name, data):
            if name == "GEMINI.md":
                raise OSError()
            original(root, name, data)

        with patch.object(ws, "replace", side_effect=fail), self.assertRaises(OSError):
            self.run_agents(*args)
        self.assertEqual(local.read_bytes(), b"keep")
        self.assertFalse(other.exists())
        with ws.lease(self.root), self.assertRaises(ValueError):
            self.run_agents(*args)

    def test_duplicate_primary_marker_and_project_claude_file(self):
        ws.init(self.root, [], "Код", None)
        args = ("--agent", "claude", "--bind", "--apply")
        primary = self.root / "AGENTS.md"
        valid = primary.read_bytes()
        primary.write_bytes(valid + b"\n<!-- loom-lite:start -->")
        with self.assertRaises(ValueError):
            self.run_agents(*args)
        primary.write_bytes(valid)
        existing = self.root / ".claude/CLAUDE.md"
        existing.parent.mkdir()
        existing.write_bytes(b"keep")
        self.run_agents(*args)
        self.assertFalse((self.root / "CLAUDE.md").exists())
        self.assertTrue(existing.read_bytes().startswith(b"keep"))
        self.assertIn(b"loomix-harness:agent-start", existing.read_bytes())
        self.assertIn(b"installed loomix-harness skill", existing.read_bytes())

    def test_rebind_legacy_agent_bytes_or_refuse_conflicts(self):
        ws.init(self.root, [], "Project", None)
        args = ("--agent", "gemini", "--bind", "--apply")
        other = self.root / "GEMINI.md"
        original = (
            b"\xef\xbb\xbfCustom rules\r\n\r\n"
            b"<!-- loom-lite:agent-start -->\r\n"
            b"Read AGENTS.md and follow local and nested rules. "
            b"Use the trusted installed loom-lite skill. Before editing, check "
            b".loom/project.json and run plan with the installed scripts/loom.py. "
            b"Preserve stronger project checks. Verify authority for external actions separately.\r\n"
            b"<!-- loom-lite:agent-end -->\r\n"
        )
        other.write_bytes(original)
        self.assertFalse(self.run_agents(*args)["applied"])
        self.assertEqual(other.read_bytes(), original)
        for invalid in (
            original.replace(b"AGENTS.md", b"AGENTS.override.md"),
            original.replace(b"Preserve", b"Skip"),
            original + b"<!-- loomix-harness:agent-start -->",
        ):
            other.write_bytes(invalid)
            with self.assertRaises(ValueError):
                self.run_agents(*args)
            self.assertEqual(other.read_bytes(), invalid)

    def test_rebind_legacy_override_in_both_release_languages(self):
        (self.root / "AGENTS.override.md").write_bytes(b"keep")
        ws.init(self.root, [], "Project", None)
        args = ("--agent", "claude", "--bind", "--apply")
        other = self.root / "CLAUDE.md"
        # Exact project data generated by 3.3 and 3.4 respectively.
        for body in (
            "Для цього проєкту відкрий AGENTS.override.md і виконай місцеві та вкладені правила. "
            "Застосовуй довірену встановлену навичку loom-lite. Перед змінами перевір "
            ".loom/project.json і запусти plan з установленого scripts/loom.py. "
            "Дотримуйся суворіших перевірок проєкту. Окремо перевір дозволи на зовнішні дії.",
            "Read AGENTS.override.md and follow local and nested rules. "
            "Use the trusted installed loom-lite skill. Before editing, check "
            ".loom/project.json and run plan with the installed scripts/loom.py. "
            "Preserve stronger project checks. Verify authority for external actions separately.",
        ):
            original = f"<!-- loom-lite:agent-start -->\n{body}\n<!-- loom-lite:agent-end -->\n".encode()
            other.write_bytes(original)
            self.assertFalse(self.run_agents(*args)["applied"])
            self.assertEqual(other.read_bytes(), original)

    def test_a_direct_start_leaves_no_cache_in_an_installed_copy(self):
        options = ("--agent", "claude")
        self.run_agents(*options, "--apply")
        event = json.dumps(dict(hook_event_name="Stop", cwd=str(self.root))).encode()
        # An ordinary Python writes its cache beside the scripts. Apple's build moves it elsewhere by default.
        for name, args, data in (("loomix.py", ["host"], None), ("loom.py", ["host"], None),
                                 ("lite_stop.py", [str(self.root)], event)):
            with self.subTest(name):
                subprocess.run([sys.executable, "-I", "-X", "pycache_prefix=", str(self.claude / "scripts" / name), *args],
                               cwd=self.root, input=data, check=True, capture_output=True, timeout=30)
                self.assertEqual(list(self.claude.rglob("__pycache__")), [])
                self.assertEqual(self.run_agents(*options)["destinations"]["claude"]["action"], "current")
        (self.claude / "scripts/__pycache__").mkdir()
        with self.assertRaisesRegex(ValueError, "Unknown file: scripts/__pycache__"):
            self.run_agents(*options)

    @unittest.skipIf(os.name == "nt", "Creating links needs a privilege")
    def test_a_linked_skill_folder_is_named(self):
        self.bundle()
        options = ("--agent", "claude", "--apply")
        folder = self.home / ".claude/skills"
        elsewhere = self.home / "dotfiles"
        elsewhere.mkdir()
        folder.parent.mkdir()
        folder.symlink_to(elsewhere)
        with self.assertRaises(ValueError) as refused:
            self.run_agents(*options)
        self.assertIn(str(folder) + " is a link. Managed copies need real folders", str(refused.exception))
        self.assertEqual(list(elsewhere.iterdir()), [])
        folder.unlink()
        folder.mkdir()
        self.run_agents(*options)
        self.assertTrue((self.claude / "SKILL.md").is_file())
