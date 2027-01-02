"""Public CLI tests against synthetic, isolated checkouts."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_flow
from freeze_fixture import freeze, reopen
import gate
import receipts
import workspace as ws

OK = dict(passed=1, failed=0, skipped=0)


class Fixture(unittest.TestCase):
    cli = test_flow.Work.cli

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.root = self.base / "checkout"
        self.root.mkdir()
        test_flow.Work.prepare(self)
        self.cfg = ws.read(self.root, ws.CONFIG)
        argv = ["{python}", "-I", "check.py"]
        self.cfg["checks"].extend(dict(id=k, argv=argv, covers=[]) for k in ("dep", "other", "peer"))
        self.cfg["preflight"] = dict(
            always=["lint"], required=["request.txt"],
            adapters=[dict(id="lint", argv=argv)],
            areas=[
                dict(id="draft", paths=["app.py"], tests=["save"], depends=["lib"]),
                dict(id="lib", paths=["lib/*"], tests=["dep"], depends=[]),
                dict(id="reader", paths=["reader/*"], tests=["peer"], depends=["lib"]),
                dict(id="outside", paths=["export/*"], tests=["other"], depends=[]),
            ],
        )
        self.store()

    def store(self):
        ws.save(self.root, ws.CONFIG, self.cfg)

    def key(self):
        return self.cli("plan")["candidate"]

    def snapshot(self):
        self.cli("preflight", "--snapshot", "--trust", self.key())

    def age(self):
        """Give the fixture an older date, so only later writes look new."""
        for path in self.root.rglob("*"):
            if path.is_symlink():
                # The diagnostic uses lstat, so backdate the alias itself too.
                os.utime(path, (10**9, 10**9), follow_symlinks=False)
            elif path.is_file():
                os.utime(path, (10**9, 10**9))


class Selection(Fixture):
    def test_timing_limit_and_automatic_reason(self):
        import timing
        p = dict(candidate="0" * 64, level="standard")
        for n in range(52):
            action = "test" if n > 1 else "preflight"
            attempt = timing.Attempt(self.root, p, {}, action, "auto", f"{n:032x}")
            if n == 0:
                self.assertEqual(attempt.row["reason"], "first")
            if n == 1:
                self.assertEqual(attempt.row["reason"], "retry")
            attempt.finish("tested")
        rows = self.cli("timings", "--last", "50")["attempts"]
        self.assertEqual(len(rows), 50)
        self.assertEqual(rows[0]["reason"], "next-stage")
        self.assertEqual(rows[-1]["run"], f"{51:032x}")

    def test_mapless_project_and_adapters_do_not_invent_coverage(self):
        spec = self.cfg.pop("preflight")
        self.store()
        self.snapshot()
        self.source.write_bytes(b"state=1")
        summary = self.cli("preflight")
        self.assertEqual(summary["selection"], "no-map")
        self.assertEqual(set(summary["selected"]), {"save", "other", "dep", "peer"})
        self.cfg["preflight"] = spec
        self.cfg["checks"][0]["covers"] = ["python"]
        self.store()
        self.assertIn("regression", self.cli("plan")["missing"])
        with patch.object(gate, "invoke") as invoke:
            self.cli("qualify", "--trust", self.key(), fail=True)
            invoke.assert_not_called()

    def test_preview_and_dependency_closure(self):
        with patch.object(gate, "invoke", return_value=OK) as call:
            all_ids = ["dep", "lint", "other", "peer", "save"]
            self.assertEqual(self.cli("preflight")["selected"], all_ids)
            self.cli("preflight", "--snapshot", "--trust", "bad", fail=True)
            self.snapshot()
            self.assertEqual(self.cli("preflight")["selected"], all_ids)
            old = self.key()
            self.source.write_bytes(b"state=1")
            self.assertEqual(self.cli("preflight")["selected"], ["dep", "lint", "peer", "save"])
            self.cli("preflight", "--trust", old, fail=True)
            call.assert_not_called()
            self.doc.write_bytes(b"New contract")
            self.assertEqual(self.cli("preflight")["selection"], "unmapped-input")
            (self.root / "new.py").touch()
            self.assertEqual(self.cli("preflight")["selection"], "inventory-change")
            self.assertEqual(self.cli("preflight")["selected"], all_ids)

    def test_subset_never_qualifies_or_inherits_previous_seal(self):
        self.snapshot()
        self.source.write_bytes(b"state=1")
        k = self.key()
        with patch.object(gate, "invoke", return_value=OK) as call:
            result = self.cli("preflight", "--trust", k)
            self.assertEqual(result["status"], "preflight-passed")
            self.assertFalse(result["admission"])
            self.assertEqual(call.call_count, 4)
            self.cli("seal", fail=True)
            call.reset_mock()
            full = self.cli("qualify", "--trust", k)
            self.assertEqual(set(full["checks"]), {"dep", "other", "peer", "save"})
            self.assertEqual([c.args[0]["id"] for c in call.call_args_list],
                             ["lint", "save", "dep", "other", "peer"])
            self.cli("seal")
            self.cli("verify")
            call.side_effect = [dict(OK, skipped=1)]
            self.cli("preflight", "--trust", k, "--reason", "fix", fail=True)
            self.cli("verify", fail=True)
            rows = self.cli("timings", "--last", "2")["attempts"]
            self.assertEqual([x["status"] for x in rows], ["qualified", "failed"])
            self.assertEqual(rows[-1]["reason"], "fix")
            self.assertEqual(rows[-1]["stages"][-1]["status"], "failed")
            self.assertTrue(all("end" in r and r["ms"] >= 0 for r in rows))
            self.assertNotIn("app.py", json.dumps(rows))

    def test_e1_and_declared_requirements_take_priority(self):
        self.cfg["preflight"]["areas"][0]["tests"] = ["dep"]
        self.store()
        test_flow.Work.setup_task(self)
        self.cli("preflight", "--snapshot", "--trust", self.key(), fail=True)
        self.assertEqual(self.cli("preflight")["selected"], ["dep", "lint", "peer", "save"])

    def test_model_trace_and_registry_fail_closed(self):
        model = dict(name="draft", states=["new", "saved"], initial="new", terminal=["saved"],
                     edges=[["new", "save", "saved", False]])
        self.cfg["models"] = [dict(id="path", graph=model, argv=["unused"])]
        self.cfg["preflight"]["areas"][0]["tests"].append("path")
        self.store()
        self.snapshot()
        self.source.write_bytes(b"state=1")
        self.assertIn("path", self.cli("preflight")["selected"])
        with patch.object(gate, "invoke", return_value=OK):
            msg = self.cli("preflight", "--trust", self.key(), fail=True)
            self.assertIn("State trace", msg)
        self.cfg["preflight"]["areas"][0]["depends"] = ["missing"]
        self.store()
        self.cli("plan", fail=True)

    def test_hidden_input_cannot_bypass_candidate(self):
        (self.root / ".local").mkdir()
        (self.root / ".local" / "rule").write_bytes(b"contract")
        self.cfg["preflight"]["required"].append(".local/rule")
        self.store()
        self.cli("plan", fail=True)

    def test_untrusted_diagnostics_and_early_adapter_guard(self):
        ws.save(self.root, ws.CACHE + "timings.json", [{"debug": "PRIVATE"}])
        self.assertNotIn("PRIVATE", self.cli("timings", fail=True))
        import flow
        t = dict(presentation=["quick.py"], packages=[dict(paths=["quick.py"])])
        self.cfg["preflight"]["adapters"][0]["argv"] = ["{python}", "quick.py"]
        with self.assertRaises(ValueError):
            flow.guard({}, t, self.cfg)

    def test_missing_required_prevents_expensive_work(self):
        k = self.key()
        self.cfg["preflight"]["required"].append("contract.md")
        self.store()
        with patch.object(gate, "invoke") as invoke:
            self.cli("preflight", fail=True)
            self.cli("qualify", "--trust", k, fail=True)
            invoke.assert_not_called()

    def test_changed_during_execution(self):
        def change(*args):
            self.source.write_bytes(b"state=2")
            return OK

        if os.name != "nt":  # A link that the inventory lists must not hide the reason.
            (self.root / "CLAUDE.md").symlink_to("AGENTS.md")
            self.cli("adapt", "--apply")
        key = self.key()
        self.age()
        if os.name != "nt":
            self.assertEqual((self.root / "CLAUDE.md").lstat().st_mtime, 10**9)
        os.utime(self.root / "request.txt", (time.time() + 9000,) * 2)
        with patch.object(gate, "invoke", side_effect=change):
            self.assertIn("changed while testing. Written meanwhile: app.py",
                          self.cli("preflight", "--trust", key, fail=True))

    def test_upgrade_lost_signal_preserves_rules(self):
        before = ws.read(self.root, ws.LOCK)
        before["version"] = "older"
        before["discovery"]["signals"]["localization"] = "old.xlf"
        ws.save(self.root, ws.LOCK, before)
        self.assertEqual(self.cli("upgrade")["removed_profiles"], ["localization"])
        self.cli("upgrade", "--apply", fail=True)
        self.assertEqual(ws.read(self.root, ws.LOCK), before)
        self.cfg["profiles"] = ["localization"]
        self.store()
        data = {k: (self.root / k).read_bytes() for k in ("AGENTS.md", ws.CONFIG, "check.py")}
        self.cli("upgrade", "--apply")
        self.assertEqual(data, {k: (self.root / k).read_bytes() for k in data})
        self.assertIn("localization", self.cli("plan")["profiles"])
        self.cli("rollback", "--apply")
        self.assertEqual(ws.read(self.root, ws.LOCK), before)


@unittest.skipUnless(shutil.which("git"), "Git needed for native worktree checks")
class Reports(Fixture):
    def git(self, root, *args):
        env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
        env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
        subprocess.run(["git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
                        "-c", "core.autocrlf=false", *args], cwd=root, env=env,
                       capture_output=True, check=True)

    def setUp(self):
        super().setUp()
        self.source.write_bytes(b"state=1")
        self.cfg["reports"] = dict(directory="tmp/results", files=["gate.json"], check="save")
        self.store()
        (self.root / ".gitignore").write_bytes(b"/tmp/\n")
        self.cli("adapt", "--apply")
        self.git(self.root, "init")
        self.git(self.root, "add", ".")
        self.git(self.root, "commit", "-m", "fixture")
        self.peer = self.base / "linked tree"
        self.git(self.root, "worktree", "add", "--detach", str(self.peer))
        self.file = self.peer / "tmp/results/gate.json"
        self.file.parent.mkdir(parents=True)
        self.file.write_bytes(b'{"ok":true}')
        self.local = self.root / receipts.DEST

    def transfer(self, fail=False, source=None):
        # A rejected transfer must reach receipt validation, even after a failed attempt.
        with patch.object(receipts, "prepare", wraps=receipts.prepare) as prepare:
            result = self.cli("qualify", "--trust", self.key(),
                              "--reports-from", str(source or self.peer), fail=fail)
            prepare.assert_called_once()
            return result

    def test_native_challenge_does_not_survive_reopening(self):
        self.cfg["reports"]["freeze"] = "gate.json"
        self.store()
        self.git(self.root, "commit", "-am", "bind native receipts")
        self.git(self.peer, "checkout", "--detach", receipts.git(self.root, "rev-parse", "HEAD"))
        freeze(self.cli, self.cli("plan"))
        ticket = self.cli("admit", "ready", "--trust", self.key())["freeze"]
        self.file.write_text(json.dumps({"loomix_freeze": ticket}))
        self.transfer()
        self.local.rename(self.local.with_name("previous"))
        reopen(self.cli, "A report was incomplete and needs new observations.")
        freeze(self.cli, self.cli("plan"))
        self.assertIn("Regenerate", self.transfer(fail=True))

    def test_two_pass_first_transfer_and_changed_report(self):
        self.source.write_bytes(b"state=0")
        self.git(self.root, "commit", "-am", "starting point")
        test_flow.Work.setup_task(self, more=["--two-pass"])
        self.git(self.root, "add", ".")
        self.git(self.root, "commit", "-m", "first pass")
        self.git(self.peer, "checkout", "--detach", receipts.git(self.root, "rev-parse", "HEAD"))
        k = self.key()
        self.cli("test", "--trust", k, "--reports-from", str(self.peer))
        staged = self.local / "gate.json"
        staged.write_bytes(b'{"changed":true}')
        self.cli("checkpoint", "--candidate", k, fail=True)
        staged.write_bytes(self.file.read_bytes())
        self.cli("checkpoint", "--candidate", k)
        self.local.rename(self.local.with_name("phase-a"))
        self.source.write_bytes(b"state=1 # presentation")
        self.git(self.root, "commit", "-am", "presentation")
        self.git(self.peer, "checkout", "--detach", receipts.git(self.root, "rev-parse", "HEAD"))
        self.file.write_bytes(b'{"ok":true,"pass":"B"}')
        freeze(self.cli, self.cli("plan"))
        self.assertEqual(self.transfer()["status"], "qualified")

    def test_stage_exact_set_and_recheck_on_verify(self):
        self.file.with_name("private.txt").write_bytes(b"unrelated")
        freeze(self.cli, self.cli("plan"))
        self.transfer()
        self.assertEqual([p.name for p in self.local.iterdir()], ["gate.json"])
        self.cli("seal")
        self.cli("verify")
        staged = self.local / "gate.json"
        staged.write_bytes(b'{"ok":false}')
        self.cli("verify", fail=True)
        reopen(self.cli, "Recheck native receipts after the staged report changed.")
        freeze(self.cli, self.cli("plan"))
        self.assertIn("empty destination", self.transfer(fail=True))
        self.assertEqual(staged.read_bytes(), b'{"ok":false}')
        staged.unlink()
        error = self.cli("qualify", "--trust", self.key(), fail=True)
        self.assertIn("exact local native report set", error)

    def test_reports_of_an_earlier_commit_need_a_new_import(self):
        freeze(self.cli, self.cli("plan"))
        self.transfer()
        self.source.write_bytes(b"state=2")
        self.git(self.root, "commit", "-am", "next change")
        reopen(self.cli, "The next change needs its own reviews.")
        freeze(self.cli, self.cli("plan"))
        # The old report says nothing about this commit, and both refusals name the folder.
        for args in ([], ["--reports-from", str(self.peer)]):
            text = self.cli("qualify", "--trust", self.key(), *args, fail=True)
            self.assertIn(".loom/local/native", text)
            self.assertIn("aside", text)
        self.assertEqual((self.local / "gate.json").read_bytes(), b'{"ok":true}')
        self.local.rename(self.local.with_name("native-old"))
        self.transfer(fail=True)  # The native tree still has the old commit.
        self.git(self.peer, "checkout", "--detach", receipts.git(self.root, "rev-parse", "HEAD"))
        self.assertEqual(self.transfer()["status"], "qualified")
        self.cli("seal")
        self.cli("verify")

    def test_reports_placed_by_hand_keep_working(self):
        freeze(self.cli, self.cli("plan"))
        self.transfer()
        self.git(self.root, "commit", "--allow-empty", "-m", "next commit")
        reopen(self.cli, "The next commit needs its own reviews.")
        freeze(self.cli, self.cli("plan"))
        imported = self.local.with_name("native-old")
        self.local.rename(imported)
        self.local.mkdir()
        (self.local / "gate.json").write_bytes((imported / "gate.json").read_bytes())
        os.utime(self.local / "gate.json", (10**9, 10**9))
        self.assertEqual(self.cli("qualify", "--trust", self.key())["status"], "qualified")

    def test_copied_link_is_rejected(self):
        duplicate = self.base / "duplicate"
        shutil.copytree(self.peer, duplicate)
        freeze(self.cli, self.cli("plan"))
        self.transfer(fail=True, source=duplicate)
        self.assertFalse(self.local.exists())

    def test_invalid_dirty_ambiguous_linked_and_wrong_head(self):
        freeze(self.cli, self.cli("plan"))
        for body in [b"[]", b'{"x":1,"x":2}', b'{"x":NaN}', b'{"x":']:
            self.file.write_bytes(body)
            self.transfer(fail=True)
            self.assertFalse(self.local.exists())
        self.file.write_bytes(b'{"x":1}')
        alias = self.file.with_name("link")
        os.link(self.file, alias)
        self.transfer(fail=True)
        alias.unlink()
        (self.peer / "app.py").write_bytes(b"state=2")
        self.transfer(fail=True)
        self.git(self.peer, "commit", "-am", "another revision")
        self.transfer(fail=True)
        self.assertFalse(self.local.exists())
