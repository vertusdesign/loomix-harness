"""Proof integrity through the public dispatcher, using disposable checkouts."""

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_flow
import lanes
import workspace as ws
import check_inputs


class Gate(unittest.TestCase):
    def setUp(self):
        t = test_flow.Work()
        self.addCleanup(t.doCleanups)
        t.setUp()
        self.root, self.cli = t.root, t.cli
        t.source.write_bytes(b"state=1")
        self.task = t

    def git(self, *args):
        return lanes.git(self.root, "-c", "core.autocrlf=false", "-c", "user.name=Fixture",
                         "-c", "user.email=local@example.invalid", *args)

    def test_diagnostic_cannot_become_qualification_by_status_change(self):
        p = self.cli("plan")
        self.cli("test", "--trust", p["candidate"])
        path = ws.CACHE + p["candidate"] + ".json"
        obj = ws.read(self.root, path)
        obj["status"] = "qualified"
        ws.save(self.root, path, obj)
        self.cli("admit", "status", fail=True)
        self.cli("seal", fail=True)
        self.cli("verify", fail=True)

    def test_changed_evidence_before_seal_or_review(self):
        key = self.task.qualify()
        path = ws.CACHE + key + ".json"
        obj = ws.read(self.root, path)
        obj["record"]["checks"]["save"]["passed"] += 1
        ws.save(self.root, path, obj)
        self.task.review(key, fail=True)
        self.cli("seal", fail=True)
        self.task.qualify()
        self.cli("seal")
        self.assertEqual(self.cli("verify")["checks"]["save"]["passed"], 1)

    def test_changed_diagnostic_cannot_seed_a_checkpoint(self):
        self.task.source.write_bytes(b"state=0")
        self.task.setup_task(more=("--two-pass",))
        key = self.cli("plan")["candidate"]
        self.cli("test", "--trust", key)
        path = ws.CACHE + key + ".json"
        obj = ws.read(self.root, path)
        obj["record"]["checks"]["save"]["passed"] += 1
        ws.save(self.root, path, obj)
        self.cli("checkpoint", "--candidate", key, fail=True)
        self.cli("test", "--trust", key)
        self.cli("checkpoint", "--candidate", key)

    def clean_project(self):
        self.git("init", "-q")
        (self.root / ".gitignore").write_bytes(b"extra.py\n")
        cfg = ws.config(self.root)
        cfg["execution"]["clean"] = True
        ws.save(self.root, ws.CONFIG, cfg)
        self.cli("adapt", "--apply")
        self.git("add", "-A")
        self.git("commit", "-qm", "fixture")

    def test_clean_requirement_extends_through_result_and_seal(self):
        self.clean_project()
        key = self.task.qualify()
        extra = self.root / "extra.py"
        extra.touch()
        self.cli("seal", fail=True)
        extra.unlink()
        self.cli("seal")
        self.cli("verify")
        extra.touch()
        self.cli("verify", fail=True)
        self.assertEqual(self.cli("report")["status"], "unverified")
        extra.unlink()
        self.cli("verify")
        self.git("update-index", "--assume-unchanged", "app.py")
        self.cli("verify", fail=True)
        self.git("update-index", "--no-assume-unchanged", "app.py")
        self.assertEqual(self.cli("verify")["candidate"], key)

    def test_adapter_leaves_ignored_output_in_required_clean_tree(self):
        self.task.source.write_bytes(b"state=1\nopen('extra.py','w').close()")
        self.clean_project()
        key = self.cli("plan")["candidate"]
        self.cli("qualify", "--trust", key, fail=True)
        (self.root / "extra.py").unlink()
        self.cli("seal", fail=True)

    def test_ignored_test_cannot_silently_change_default_discovery(self):
        self.git("init", "-q")
        (self.root / ".gitignore").write_bytes(
            b"tests/test_hidden.py\ndist/\ntests/log/\ntests/helper.*\n")
        start = self.root / "tests"
        start.mkdir()
        body = b"import unittest\nclass Case(unittest.TestCase):\n def test_save(self): pass\n"
        (start / "test_valid.py").write_bytes(body)
        cfg = ws.config(self.root)
        cfg["checks"][0]["argv"] = ["{python}", "-I", "-B", "{loom}/scripts/adapter.py",
                                    "unittest", "--start", "tests"]
        ws.save(self.root, ws.CONFIG, cfg)
        self.cli("adapt", "--apply")
        key = self.task.qualify()
        self.cli("seal")
        (self.root / "dist").mkdir()
        (self.root / "dist/test_irrelevant.py").touch()
        (start / "log").mkdir()
        (start / "log/output.log").touch()
        self.cli("verify")
        hidden = start / "test_hidden.py"
        hidden.write_bytes(body.replace(b"pass", b"self.fail()"))
        self.cli("verify", fail=True)
        self.cli("qualify", "--trust", key, fail=True)
        hidden.unlink()
        cache = start / "__pycache__"
        cache.mkdir(exist_ok=True)
        (cache / "helper.cpython-39.pyc").touch()
        self.cli("verify")
        for suffix in (".pyc", ".so", ".pyd"):
            omitted = start / ("helper" + suffix)
            omitted.touch()
            self.cli("verify", fail=True)
            omitted.unlink()
        self.cli("verify")

    def test_reviewed_inventory_for_local_checks_and_junit(self):
        fixture = self.root / "tests"
        fixture.mkdir()
        (fixture / "ignored").mkdir()
        (fixture / "ignored/helpers.py").touch()
        files = {"tests/unit.py": None}
        argv = ["{python}", "-I", "{loom}/scripts/adapter.py", "unittest", "--start=tests"]
        cfg = {"checks": [], "lite": {"checks": {"unit": argv}}}
        with self.assertRaisesRegex(ValueError, "Ignored input"):
            check_inputs.discovery(self.root, cfg, files, {"tests/ignored"}, selected=["unit"])
        for invalid in (["--start"], ["--start", "../outside"], ["--start", "missing"]):
            argv[4:] = invalid
            with self.assertRaises(ValueError):
                check_inputs.discovery(self.root, cfg, files, set(), selected=["unit"])
        argv[3:] = ["junit", "--expected-cases", "tests/cases.json", "--", "runner", "{xml}"]
        with self.assertRaisesRegex(ValueError, "expected case"):
            check_inputs.discovery(self.root, cfg, files, set(), selected=["unit"])
        files["tests/cases.json"] = None
        check_inputs.discovery(self.root, cfg, files, set(), selected=["unit"])
