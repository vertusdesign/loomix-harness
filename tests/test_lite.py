"""Exercise local iteration against real Git snapshots and isolated tools."""

import contextlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

HOME = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HOME / "scripts"))
import gate
import lanes
import lite
import loom
import model_policy
import workspace as ws


class Local(unittest.TestCase):
    def cli(self, *args, code=0):
        with (patch.object(sys, "argv", ["loomix", "--root", str(self.root), *args]),
              contextlib.redirect_stdout(io.StringIO()) as out,
              contextlib.redirect_stderr(io.StringIO()) as err):
            result = loom.main()
        self.assertEqual(result, code, (args, err.getvalue(), out.getvalue()[:450]))
        return json.loads(out.getvalue()) if code != 2 else err.getvalue()

    def git(self, *args):
        return lanes.git(self.root, "-c", "user.name=Fixture", "-c", "user.email=a@example.org",
                         "-c", "commit.gpgSign=false", *args)

    def file(self, path, text):
        item = self.root / path
        item.parent.mkdir(parents=True, exist_ok=True)
        item.write_bytes(text.encode())
        return item

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve() / "app"
        self.root.mkdir()
        home = patch.object(Path, "home", return_value=self.root.parent)
        home.start()
        self.addCleanup(home.stop)
        self.git("init", "-q")
        self.git("config", "core.autocrlf", "false")
        self.ui = self.file("Sources/App/UI/Title.swift", 'Text("Ready")')
        self.file("Sources/App/UI/CaptureController.swift", "capture()")
        self.file("scripts/check.py", """from pathlib import Path
import sys
if Path('.loom/local/mutate').exists():
    Path('Sources/App/UI/Title.swift').write_text('unexpected')
if Path('.loom/local/fail').exists() or any(not p.read_bytes() for p in Path('Resources').rglob('*.strings')):
    sys.exit(1)
""")
        for i in range(24):
            self.file("Resources/l10n/lang%d/Label.strings" % i, '"label"="ready";')
        self.file("app/src/v3/res/raw/watchface.xml", "<WatchFace/>")
        self.file("app/src/v3/AndroidManifest.xml", "<manifest/>")
        self.cli("init", "--profile", "macos", "--goal", "Labels")
        cfg = ws.config(self.root)
        spec, watch = (json.loads((HOME / "examples" / ("lite-" + stem + ".json")).read_text("utf8"))
                       for stem in ("macos", "wff"))
        spec["areas"].extend(watch["areas"])
        spec["checks"].update(watch["checks"])
        for key in spec["checks"]:
            spec["checks"][key] = ["{python}", "-I", "-B", "scripts/check.py"]
        cfg["lite"] = spec
        ws.save(self.root, ws.CONFIG, cfg)
        self.git("add", ".")
        self.git("commit", "-qm", "Baseline")
        self.base = self.git("rev-parse", "HEAD")
        self.cli("lite", "--anchor", self.base)

    def run_local(self, item, code=0):
        return self.cli("--session", "author", "lite", "--run", "--trust", item["diff"], code=code)

    def test_localized_label_and_build_with_real_failure(self):
        self.assertEqual(self.cli("route", "change")["mode"], "PREVIEW")
        for p in self.root.rglob("*.strings"):
            p.write_bytes(b'"label"="done";')
        self.ui.write_bytes(b'Text("Done")')
        plan = self.cli("route", "feature", "--with-plan", "--read")
        self.assertEqual((plan["mode"], plan["plan"]["level"]), ("LITE", "strict"))
        self.assertEqual(set(plan["guides"]), {"lite"})
        self.assertEqual(plan["local"]["files"], 25)
        self.assertEqual(plan["local"]["checks"], ["l10n", "build"])
        self.assertEqual(self.run_local(plan["local"])["status"], "passed")
        self.assertFalse(self.cli("lite", "--gate")["release_evidence"])
        self.cli("verify", code=2)
        next(self.root.rglob("*.strings")).write_bytes(b"")
        self.assertEqual(self.run_local(self.cli("lite"), 1)["failed"], "l10n")
        self.cli("lite", "--gate", code=1)

    def test_commit_is_not_a_reset_and_staging_is_bound(self):
        self.ui.write_bytes(b"new")
        self.git("add", ".")
        item = self.cli("lite")
        self.run_local(item)
        self.git("commit", "-qm", "Label")
        self.assertEqual(self.cli("lite", "--gate", code=1)["status"], "missing")
        self.assertEqual(self.cli("lite")["base"], self.base)
        self.run_local(item, 2)
        self.ui.write_bytes(b"changed")
        self.assertEqual(self.cli("lite", code=1)["tier"], "full")
        self.git("add", ".")
        self.ui.write_bytes(b"partial")
        self.assertEqual(self.cli("lite", code=1)["tier"], "full")
        self.cli("lite", "--anchor", self.base, code=2)

    def test_strict_rules_and_new_paths(self):
        self.file("Sources/App/UI/Header.swift", "struct Header {}")
        self.assertEqual(self.cli("route", "ui", "--with-plan")["mode"], "LITE")
        self.cli("plan", code=2)
        self.assertEqual(self.cli("lite", "--risk", "data", code=1)["tier"], "full")
        self.file(".loom/new.json", "{}")
        self.assertEqual(self.cli("lite", code=1)["tier"], "full")

    def test_sensitive_changes_take_precedence(self):
        self.ui.write_bytes(b"Text()")
        for intent in (("change", "--risk", "data"), ("change", "--level", "strict"),
                       ("change", "release"), ("change", "--risk", "permission")):
            self.assertEqual(self.cli("route", *intent)["mode"], "FULL")
        for name, body in (("Sources/App/UI/CaptureController.swift", "run()"),
                           ("Sources/App/UI/Other.swift", "removeItem()"),
                           ("Sources/App/UI/Keys.entitlements", "test"), ("Unknown.swift", "new"),
                           ("app/src/v3/AndroidManifest.xml", "test"), ("scripts/check.py", "exit()")):
            p = self.root / name
            old = p.read_bytes() if p.exists() else None
            self.file(name, body)
            self.assertEqual(self.cli("lite", code=1)["tier"], "full")
            p.unlink() if old is None else p.write_bytes(old)
        self.ui.unlink()
        self.assertEqual(self.cli("lite", code=1)["tier"], "full")

    def test_standard_requires_separate_review_on_this_run(self):
        self.ui.write_bytes(b"URLSession.shared")
        self.assertEqual(self.cli("route", "change")["mode"], "STANDARD")
        self.file("app/src/v3/res/raw/watchface.xml", "<WatchFace width='320'/>")
        item = self.cli("lite")
        run = self.run_local(item, 1)
        self.assertEqual(run["status"], "review")
        args = ["lite", "--approve", run["run"], "--trust", item["diff"], "--finding",
                "Checked the failure state and retry"]
        self.cli("--session", "author", *args, code=2)
        self.cli("--session", "review", *args)
        self.assertEqual(self.cli("lite", "--gate")["status"], "passed")
        self.run_local(item, 1)
        self.cli("--session", "review", *args, code=2)
        self.cli("lite", "--gate", code=1)

    def test_failed_repeat_and_mid_run_edit_invalidate_success(self):
        self.ui.write_bytes(b"change")
        item = self.cli("lite")
        self.run_local(item)
        self.file(".loom/local/fail", "").touch()
        self.run_local(item, 1)
        self.cli("lite", "--gate", code=1)
        (self.root / ".loom/local/fail").unlink()
        self.file(".loom/local/mutate", "")
        self.run_local(item, 2)
        self.ui.write_bytes(b"change")
        self.cli("lite", "--gate", code=1)

    def test_no_rule_substitution_or_stale_record(self):
        self.ui.write_bytes(b"change")
        item = self.cli("lite")
        cfg = ws.config(self.root)
        cfg["lite"]["checks"]["build"] = ["unknown"]
        ws.save(self.root, ws.CONFIG, cfg)
        with patch.object(lite, "_check") as check:
            self.assertEqual(self.run_local(item, 1)["tier"], "full")
            check.assert_not_called()
        cfg["lite"]["areas"][0]["checks"] = []
        ws.save(self.root, ws.CONFIG, cfg)
        self.assertIn("lite.areas", self.cli("lite", code=2))

    def test_claude_stop_once_and_alias(self):
        self.ui.write_bytes(b"change")
        for active in (True, False):
            event = dict(cwd=str(self.root), hook_event_name="Stop", stop_hook_active=active)
            out = subprocess.check_output([sys.executable, "-I", "-B", str(HOME / "scripts/lite_stop.py"),
                                           str(self.root)], input=json.dumps(event).encode())
            if active:
                self.assertFalse(out)
            else:
                self.assertEqual(json.loads(out)["decision"], "block")
        row = dict(agent="claude", provider="anthropic", model="fable")
        self.assertTrue(model_policy.native_match("claude", row))
        self.assertFalse(model_policy.native_match("codex", row))

    def test_timeout_requires_bounded_integer(self):
        cfg = ws.config(self.root)
        for n in (0, False, 3601, "7", 30):
            cfg["checks"] = [dict(id="unit", argv=["tool"], covers=["regression"], timeout_seconds=n)]
            ws.save(self.root, ws.CONFIG, cfg)
            self.cli("plan", code=0 if n == 30 else 2)
        with patch.object(subprocess, "run", side_effect=subprocess.TimeoutExpired("tool", 30)) as run:
            with self.assertRaisesRegex(ValueError, "timeout_seconds"):
                gate.invoke(cfg["checks"][0], self.root, {})
            self.assertEqual(run.call_args.kwargs["timeout"], 30)

    def test_ignored_source_and_native_system_are_not_optional(self):
        self.file(".DS_Store", "noise")
        self.file(".claude/settings.local.json", "{}")
        self.cli("lite", "--anchor", self.base)
        self.ui.write_bytes(b"Title()")
        self.assertEqual(self.cli("lite")["tier"], "lite")
        self.file(".git/info/exclude", "Extra.swift\n")
        hidden = self.file("Sources/App/UI/Extra.swift", "removeItem()")
        self.assertEqual(self.cli("route", "change")["mode"], "FULL")
        self.assertIn("ignored", self.cli("lite", "--gate", code=1)["reasons"][0])
        hidden.unlink()
        self.file(".git/info/exclude", "Makefile\n")
        self.file("Makefile", "# unreviewed build rule").touch()
        self.assertEqual(self.cli("lite", "--gate", code=1)["tier"], "full")
        (self.root / "Makefile").unlink()
        self.file(".git/info/exclude", "Sources/App/Unreviewed/\n")
        self.file("Sources/App/Unreviewed/User.swift", "removeItem()")
        self.assertEqual(self.cli("route", "change")["mode"], "FULL")
        import execution
        cfg = ws.config(self.root)
        cfg["execution"]["host"] = "macos" if execution.HOST != "macos" else "windows"
        ws.save(self.root, ws.CONFIG, cfg)
        self.assertIn("native system", self.cli("lite", code=1)["reasons"][0])
