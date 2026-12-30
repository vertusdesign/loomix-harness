"""Exercise local scope and escalation against isolated Git histories."""

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_lite
import workspace as ws


class LocalScope(unittest.TestCase):
    def setUp(self):
        self.t = test_lite.Local()
        self.addCleanup(self.t.doCleanups)
        self.t.setUp()

    def test_observations_preserve_the_map_and_all_stronger_requirements(self):
        t = self.t
        t.ui.write_bytes(b'Text("Revised")')
        guides = ["accessibility", "visual", "proofread"]
        plan = t.cli("route", "ui", *guides, "--with-plan", "--read")
        self.assertEqual(plan["mode"], "LITE")
        self.assertEqual(plan["local"]["checks"], ["l10n", "build"])
        self.assertEqual(plan["plan"]["level"], "strict")
        self.assertTrue({"accessibility", "visual", "writing", "lite"} <= plan["guides"].keys())
        for flags in (["release"], ["--risk", "permission"], ["--level", "strict"]):
            self.assertEqual(t.cli("route", "ui", *guides, *flags)["mode"], "FULL")
        t.ui.write_bytes(b"URLSession.shared")
        self.assertEqual(t.cli("route", "ui", *guides)["mode"], "STANDARD")
        t.ui.write_bytes(b"File(path).delete()")
        self.assertEqual(t.cli("route", "ui", *guides)["mode"], "FULL")

    def test_workflow_and_export_advice_accompanies_a_mapped_edit(self):
        t = self.t
        t.ui.write_bytes(b'Text("Revised")')
        advice = ("loop-check", "agent-patterns", "media-check")
        for work in ("ui", "debug", "change"):
            plain = t.cli("route", work)
            for guide in advice:
                with self.subTest(work=work, guide=guide):
                    result = t.cli("route", work, guide, "--read")
                    self.assertEqual((result["mode"], result["local"]), ("LITE", plain["local"]))
                    self.assertIn("media-check" if guide == "media-check" else "patterns", result["guides"])
        # Advice alone is still a consultation. Work outside a mapped edit keeps the full route.
        self.assertEqual(t.cli("route", "loop-check")["mode"], "CONSULT")
        for other in ("review-synthesis", "skill-eval", "docx", "cli-adapter", "recent-research"):
            self.assertEqual(t.cli("route", "ui", "loop-check", other)["mode"], "FULL")
        for flags in (["release"], ["--risk", "permission"], ["--level", "strict"]):
            self.assertEqual(t.cli("route", "ui", *advice, *flags)["mode"], "FULL")
        t.ui.write_bytes(b"URLSession.shared")
        self.assertEqual(t.cli("route", "debug", *advice)["mode"], "STANDARD")
        t.ui.write_bytes(b"File(path).delete()")
        self.assertEqual(t.cli("route", "debug", *advice)["mode"], "FULL")

    def test_repeated_edits_count_transitions_and_keep_real_reverts(self):
        t = self.t
        for n in range(5):
            t.ui.write_bytes(("let a = %d\n" % n + "let x = 1\n" * 100).encode())
            t.git("commit", "-qam", "Revise first line")
        self.assertEqual(t.cli("lite")["tier"], "lite")
        # Toggling the same two versions still changes 200 lines per edge.
        original = t.ui.read_bytes()
        for data in (original.replace(b"x = 1", b"x = 2"), original):
            t.ui.write_bytes(data)
            t.git("commit", "-qam", "Switch version")
        self.assertEqual(t.cli("lite")["tier"], "standard")

    def test_staged_rollback_even_when_disk_matches_a_past_commit(self):
        t = self.t
        t.ui.write_bytes(b'File(path).delete()')
        t.git("commit", "-qam", "File operation")
        t.ui.write_bytes(b'Text("Label")')
        t.git("commit", "-qam", "Revert operation")
        t.ui.write_bytes(b'File(path).delete()')
        t.git("add", ".")
        t.ui.write_bytes(b'Text("Label")')
        self.assertEqual(t.cli("lite", code=1)["tier"], "full")

    def test_file_transfer_and_clipboard_calls_require_review(self):
        t = self.t
        for statement in (b"Files.delete(path)", b"try text.write(toFile: path, atomically: true)",
                          b"UIPasteboard.general.string = value", b"try handle.truncate(atOffset: 0)",
                          b"handle.write(bytes)", b"NSPasteboard.general.setData(value, forType: type)",
                          b"try await URLSession.shared.upload(for: request, from: data)"):
            with self.subTest(statement=statement):
                t.ui.write_bytes(statement)
                self.assertEqual(t.cli("lite", code=1)["tier"], "full")
        t.ui.write_bytes(b'Text("Write, upload and delete")')
        self.assertEqual(t.cli("lite")["tier"], "lite")

    def test_recursive_resource_area_does_not_cover_programs_or_locks(self):
        t = self.t
        for path in ("docs/user/go.mod", "docs/user/package-lock.json", "docs/user/build.py",
                     "docs/user/build.cjs", "docs/user/script.vue", "Resources/l10n/compile.kts",
                     "Resources/l10n/compile.swift", "Sources/App/UI/gradle.properties"):
            with self.subTest(path=path):
                item = t.file(path, "placeholder")
                self.assertEqual(t.cli("lite", code=1)["tier"], "full")
                item.unlink()
        t.file("docs/user/guide.md", "Edited instructions")
        self.assertEqual(t.cli("route", "change", "proofread")["mode"], "LITE")

    def test_unittest_discovery_in_ignored_output_invalidates_only_selected_check(self):
        t = self.t
        cfg = ws.config(t.root)
        cfg["lite"]["checks"]["build"] = [
            "{python}", "-I", "-B", "{loom}/scripts/adapter.py", "unittest", "--start", ".build"]
        ws.save(t.root, ws.CONFIG, cfg)
        t.rebase()
        t.file(".build/test_generated.py", "# omitted")
        t.file("README.md", "Label")
        self.assertEqual(t.cli("lite")["tier"], "lite")
        t.ui.write_bytes(b'Text("Revised")')
        self.assertIn("discovery", t.cli("lite", code=1)["reasons"][0])
