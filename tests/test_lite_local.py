"""Check local folders, macOS names and merges against real Git checkouts."""

import contextlib
import copy
import os
from pathlib import Path
import shutil
import sys
from types import SimpleNamespace
import unicodedata
import unittest
from unittest.mock import patch

sys.path[:0] = [str(Path(__file__).resolve().parents[1] / "scripts"), str(Path(__file__).resolve().parent)]
import lite
import test_lite
import workarea
import workspace as ws


class Renumbered:
    """File facts under another device number, as macOS can report them after a restart."""

    def __init__(self, info):
        self.info = getattr(info, "info", info)

    def __getattr__(self, key):
        return self.info.st_dev + 1 if key == "st_dev" else getattr(self.info, key)


@contextlib.contextmanager
def renumbered():
    stat, lstat = Path.stat, Path.lstat
    with (patch.object(Path, "stat", lambda path, **options: Renumbered(stat(path, **options))),
          patch.object(Path, "lstat", lambda path: Renumbered(lstat(path)))):
        yield


class LocalState(unittest.TestCase):
    def setUp(self):
        self.t = test_lite.Local()
        self.addCleanup(self.t.doCleanups)
        self.t.setUp()

    def ignore(self, *patterns, **settings):
        """Commit ignore rules and reviewed settings, then start from that revision."""
        t = self.t
        t.file(".gitignore", "\n".join(patterns) + "\n")
        cfg = ws.config(t.root)
        cfg.update(settings.pop("top", {}))
        cfg["lite"].update(settings)
        ws.save(t.root, ws.CONFIG, cfg)
        t.rebase()
        t.ui.write_bytes(b'Text("Revised")')

    def reason(self):
        return self.t.cli("lite", code=1)["reasons"][0]

    def test_target_change_through_the_real_route(self):
        t = self.t
        path = t.file("Sources/App/UI/Store.kt", 'File(\n  cacheDir,\n  "old.tmp",\n).delete()\nval a = 1\n')
        t.rebase()
        original = path.read_bytes()
        path.write_bytes(original.replace(b"a = 1", b"a = 2"))
        self.assertEqual(t.cli("route", "ui")["mode"], "STANDARD")
        path.write_bytes(original.replace(b"cacheDir", b"filesDir"))
        self.assertEqual(t.cli("route", "ui")["mode"], "FULL")
        for line, mode in ((b"subprocess.run(command)", "STANDARD"), (b"NSWorkspace.shared.recycle([url])", "FULL")):
            path.write_bytes(original)
            t.ui.write_bytes(line)
            self.assertEqual(t.cli("route", "ui")["mode"], mode)

    def test_personal_state_of_editors_and_python_is_harmless(self):
        t = self.t
        project = t.file("App.xcodeproj/project.pbxproj", "// project")
        t.file("App.xcodeproj/project.xcworkspace/contents.xcworkspacedata", "<Workspace/>")
        t.file("helpers/tool.txt", "input")
        self.ignore("xcuserdata/", "__pycache__/", "*.log", ".idea/caches", ".idea/workspace.xml")
        user = "xcuserdata/me.xcuserdatad/"
        for name in ("App.xcodeproj/project.xcworkspace/" + user + "UserInterfaceState.xcuserstate",
                     "App.xcodeproj/" + user + "xcschemes/xcschememanagement.plist",
                     "App.xcodeproj/" + user + "xcdebugger/Breakpoints_v2.xcbkptlist",
                     "helpers/__pycache__/tool.cpython-313.pyc", "old/__pycache__/gone.cpython-39.pyc",
                     "debug.log", "logs/today.log", ".idea/workspace.xml"):
            t.file(name, "state")
        self.assertEqual(t.cli("lite")["tier"], "lite")
        for name in ("App.xcodeproj/" + user + "xcschemes/Release.xcscheme", "helpers/__pycache__/tool.py",
                     "Sources/App/UI/session.log"):
            with self.subTest(name=name):
                path = t.file(name, "input")
                self.assertIn(name.rpartition("/")[0], self.reason())
                self.assertTrue(lite._hidden(t.root, name, ws.config(t.root)["lite"]))
                path.unlink()
                self.assertEqual(t.cli("lite")["tier"], "lite")
        project.write_bytes(b"// changed")
        self.assertIn("protected", self.reason())

    def test_bytecode_for_a_local_source_is_not_disposable(self):
        self.t.file("helpers/support.py", "ok = False")
        self.ignore("__pycache__/")
        self.t.file("helpers/__pycache__/support.cpython-313.pyc", "state")
        self.assertIn("helpers/__pycache__", self.reason())

    def test_mapped_area_keeps_ignored_local_state_visible(self):
        self.ignore("__pycache__/", ".DS_Store")
        for name in ("__pycache__/view.pyc", ".DS_Store"):
            with self.subTest(name=name):
                path = self.t.file("Sources/App/UI/" + name, "input")
                self.assertIn("Sources/App/UI/", self.reason())
                path.unlink()
                if path.parent.name == "__pycache__":
                    path.parent.rmdir()
        self.assertEqual(self.t.cli("lite")["tier"], "lite")

    def test_a_folder_opened_in_finder_stays_local(self):
        t = self.t
        view = "\0\0\0\1Bud1\0\0\x10"
        self.ignore("*.log")  # Finder files need no ignore rule.
        for folder in ("", "Sources/", "Sources/App/UI/", "Resources/l10n/", "Resources/l10n/lang0/"):
            t.file(folder + ".DS_Store", view)
        self.assertEqual(t.cli("lite")["tier"], "lite")
        self.assertEqual(t.cli("route", "ui")["mode"], "LITE")
        # Only Finder's own format is a view setting. Anything else under this name can be a build input.
        store = t.root / "Resources/l10n/.DS_Store"
        for data in (b"", b"\0\0\0\1Bud", b"input" + view.encode()):
            with self.subTest(data=data):
                store.write_bytes(data)
                self.assertIn("Resources/l10n/.DS_Store", self.reason())
        store.unlink()
        store.mkdir()
        (store / "a").write_bytes(view.encode())
        self.assertIn("Resources/l10n/.DS_Store", self.reason())

    def test_a_reviewed_bytecode_folder_is_accepted_by_its_exact_path(self):
        t = self.t
        for name in ("scripts/support.py", "Sources/App/UI/tool.py", "helpers/other.py"):
            t.file(name, "x = 1")
        self.ignore("__pycache__/", ignored=["scripts/__pycache__/**", "Sources/App/UI/__pycache__/**"])
        for name in ("scripts/__pycache__/support.cpython-313.pyc", "Sources/App/UI/__pycache__/tool.cpython-39.pyc"):
            t.file(name, "state")
        self.assertEqual(t.cli("lite")["tier"], "lite")
        for name in ("scripts/__pycache__/support.py", "scripts/__pycache__/nested/a.pyc",
                     "helpers/__pycache__/other.cpython-313.pyc"):
            with self.subTest(name=name):
                path = t.file(name, "input")
                self.assertIn(name.partition("__pycache__")[0] + "__pycache__", self.reason())
                path.unlink()
                if path.parent.name == "nested":
                    path.parent.rmdir()
        cfg = ws.config(t.root)
        for pattern, accepted in (("tests/a/__pycache__/**", True), ("__pycache__/**", True), ("__pycache__", False),
                                  ("**/__pycache__/**", False), ("scripts/__pycache__/a/**", False),
                                  (".loom/__pycache__/**", False), ("secrets/__pycache__/**", False),
                                  ("scripts/node_modules/**", False)):
            changed = copy.deepcopy(cfg)
            changed["lite"]["ignored"] = [pattern]
            with self.subTest(pattern=pattern):
                if accepted:
                    lite.validate(changed)
                else:
                    self.assertRaises(ValueError, lite.validate, changed)

    def test_reviewed_local_folders_are_exact(self):
        t = self.t
        names = ["node_modules/**", ".venv/**", ".vscode/**", "Pods/**", "My App.xcodeproj/xcuserdata/**", ".idea/**"]
        self.ignore("node_modules/", ".venv/", ".vscode/", "Pods/", "xcuserdata/", ".idea/caches", ".cursor/", ignored=names)
        t.file("My App.xcodeproj/xcuserdata/me.xcuserdatad/xcschemes/Mine.xcscheme", "<Scheme/>")
        for name in ("node_modules/a/index.js", ".venv/bin/python", ".vscode/settings.json", "Pods/a.m", ".idea/caches/a"):
            t.file(name, "local")
        self.assertEqual(t.cli("lite")["tier"], "lite")
        t.file(".cursor/rules.md", "rules")
        message = self.reason()
        self.assertIn("ignored input", message)
        self.assertIn(".cursor", message)
        cfg = ws.config(t.root)
        for bad in (".env", "secrets/node_modules/**", "node_modules", "src/out/**", "a /out/**", ".git/target/**"):
            changed = copy.deepcopy(cfg)
            changed["lite"]["ignored"] = [bad]
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                lite.validate(changed)

    def test_inventory_cannot_overwrite_a_normalized_name(self):
        self.t.file("left.py", "first")
        self.t.file("right.py", "second")
        spelling = ws.portable
        with patch.object(ws, "portable", side_effect=lambda n: "left.py" if n == "right.py" else spelling(n)):
            with self.assertRaisesRegex(ValueError, "collision"):
                ws.inventory(self.t.root)

    def test_measured_private_file_is_part_of_the_result(self):
        t = self.t
        secret = t.file(".env", "KEY=a")
        checks = {name: {"files": [".env"]} for name in ws.config(t.root)["lite"]["checks"]}
        used = {name for area in ws.config(t.root)["lite"]["areas"] for name in area["checks"]}
        self.assertTrue(used <= checks.keys())
        partial = dict(checks, build={"files": []})
        self.ignore(".env", top={"check_inputs": partial})
        self.assertIn(".env", self.reason())
        self.ignore(".env", top={"check_inputs": checks})
        t.ui.write_bytes(b"next label")
        item = t.cli("lite")
        t.run_local(item)
        secret.write_bytes(b"KEY=b")
        self.assertNotEqual(t.cli("lite")["diff"], item["diff"])
        self.assertEqual(t.cli("lite", "--gate", code=1)["status"], "missing")

    def test_merge_of_a_checked_branch_keeps_the_baseline(self):
        t = self.t
        main = t.git("rev-parse", "--abbrev-ref", "HEAD")
        t.git("checkout", "-qb", "topic")
        for text in (b"first", b"second"):
            t.ui.write_bytes(text)
            t.git("commit", "-qam", "Label")
        item = t.cli("lite")
        t.run_local(item)
        t.git("checkout", "-q", main)
        t.git("merge", "-q", "--no-ff", "-m", "Merge topic", "topic")
        self.assertEqual(t.cli("lite", "--gate")["status"], "passed")
        t.ui.write_bytes(b"third")
        t.git("commit", "-qam", "After the merge")
        self.assertEqual(t.cli("lite")["tier"], "lite")
        # The merged versions are still inspected.
        t.git("checkout", "-q", "topic")
        t.ui.write_bytes(b"removeItem(x)")
        t.git("commit", "-qam", "Hidden")
        t.git("revert", "--no-edit", "HEAD")
        t.git("checkout", "-q", main)
        t.git("reset", "-q", "--hard", t.base)
        t.git("merge", "-q", "--no-ff", "-m", "Merge topic", "topic")
        self.assertIn("sensitive", self.reason())
        # A merge that changes the merged files, or keeps only one side, is not transparent.
        for option in ("ours", "edit"):
            t.git("reset", "-q", "--hard", t.base)
            t.git("merge", "-q", "--no-ff", "--no-commit", *(["-s", "ours"] if option == "ours" else []), "topic")
            if option == "edit":
                t.ui.write_bytes(b"changed in the merge")
                t.git("add", ".")
            t.git("commit", "-qm", "Different merge")
            t.ui.write_bytes(b"next")
            with self.subTest(option=option):
                self.assertIn("complex history", self.reason())

    def test_two_merges_in_a_row_keep_the_baseline(self):
        t = self.t
        main = t.git("rev-parse", "--abbrev-ref", "HEAD")
        for text in (b"first", b"second"):
            t.git("checkout", "-qb", text.decode())
            t.ui.write_bytes(text)
            t.git("commit", "-qam", "Label")
            t.git("checkout", "-q", main)
            t.git("merge", "-q", "--no-ff", "-m", "Merge", text.decode())
        self.assertEqual(t.cli("lite")["tier"], "lite")
        # A second branch from the old baseline brings a side that the first one has not seen.
        t.git("checkout", "-qb", "late", t.base)
        t.file("Resources/l10n/lang0/late.strings", '"a"="b";')
        t.git("add", ".")
        t.git("commit", "-qm", "Late")
        t.git("checkout", "-q", main)
        t.git("merge", "-q", "--no-ff", "-m", "Merge", "late")
        self.assertIn("complex history", self.reason())

    @unittest.skipIf(os.name == "nt" or getattr(os, "geteuid", lambda: 0)() == 0, "Needs POSIX permissions")
    def test_unreadable_ignored_folder_is_named(self):
        self.ignore("__pycache__/")
        folder = self.t.file("helpers/__pycache__/a.pyc", "x").parent
        self.assertEqual(self.t.cli("lite")["tier"], "lite")
        folder.chmod(0)
        self.addCleanup(folder.chmod, 0o700)
        self.assertIn("change the checks: helpers", self.reason())

    @unittest.skipUnless(sys.platform == "darwin", "Accent forms of one name are different files elsewhere")
    def test_two_spellings_of_one_name_are_refused(self):
        t = self.t
        name = unicodedata.normalize("NFC", "Resources/l10n/lang0/й.strings")
        t.file(name, '"a"="b";')
        t.rebase()
        t.git("-c", "core.precomposeunicode=false", "update-index", "--add", "--cacheinfo",
              "100644,%s,%s" % (t.git("rev-parse", "HEAD:" + name), unicodedata.normalize("NFD", name)))
        t.git("commit", "-qm", "Two spellings")
        t.ui.write_bytes(b"label")
        self.assertIn("two spellings", self.reason())
        t.git("checkout", "-q", "--", t.ui.relative_to(t.root).as_posix())
        (t.root / lite.BASE).unlink()
        self.assertIn("two spellings", t.cli("lite", "--anchor", t.git("rev-parse", "HEAD"), code=2))

    @unittest.skipUnless(sys.platform == "darwin", "Accent forms of one name are different files elsewhere")
    def test_decomposed_mac_names_match_git(self):
        t = self.t
        name = "Resources/l10n/lang0/Київ й.strings"
        stored = unicodedata.normalize("NFD", name)
        self.assertNotEqual(name, stored)
        t.file(stored, '"a"="b";')
        self.assertIn(stored, {p.relative_to(t.root).as_posix() for p in t.root.rglob("*.strings")})
        self.assertIn(name, ws.inventory(t.root))
        t.ui.write_bytes(b"label")
        self.assertEqual(t.cli("lite")["files"], 2)
        t.git("add", ".")
        t.git("commit", "-qm", "Translation")
        self.assertEqual(t.cli("lite")["files"], 2)
        t.rebase()
        t.file(stored, '"a"="c";')
        self.assertEqual(t.cli("lite")["files"], 1)
        # Another spelling of the project folder is still the same checkout.
        folder = t.root.parent / unicodedata.normalize("NFD", "Мій проєкт")
        t.root.rename(folder)
        for other in (folder.with_name(unicodedata.normalize("NFC", folder.name)), folder.parent.with_name(
                folder.parent.name.swapcase()) / folder.name):
            if os.path.exists(other):
                self.assertEqual(ws.checkout(other), ws.checkout(folder))

    @unittest.skipUnless(sys.platform == "darwin", "Only macOS has a volume ID")
    def test_restart_of_a_mac_keeps_baseline_and_candidate(self):
        t = self.t
        t.ui.write_bytes(b'Text("Revised")')
        before = t.cli("lite"), t.cli("plan")["candidate"], ws.checkout(t.root), workarea.identity(t.root)
        self.assertEqual(before[0]["tier"], "lite")
        with renumbered():
            self.assertNotEqual(t.root.stat().st_dev, os.stat(t.root).st_dev)
            self.assertEqual((t.cli("lite"), t.cli("plan")["candidate"], ws.checkout(t.root), workarea.identity(t.root)),
                             before)
            # Without a volume ID the number still counts, as on a network disk.
            with patch.object(ws, "volume", lambda path, info: info.st_dev):
                self.assertNotEqual(ws.checkout(t.root), before[2])
                self.assertIn("checkout", self.reason())

    def test_disk_identity_has_a_fallback(self):
        folder, other = (SimpleNamespace(st_dev=n) for n in (1, 2))
        names = [ws.volume(self.t.root, info) for info in (folder, other)]
        if sys.platform != "darwin":
            self.assertEqual(names, [1, 2])
            return
        self.assertEqual(names[0], names[1])
        self.assertRegex(names[0], r"\A[0-9a-f]{32}\Z")
        self.assertEqual(ws.volume(self.t.root / "Sources", folder), names[0])
        for missing in ("/dev", self.t.root / "missing"):  # A virtual disk, and a folder that disappeared.
            self.assertEqual(ws.volume(missing, folder), 1)

    def test_a_copy_on_the_same_disk_is_another_checkout(self):
        copied = self.t.root.with_name("copy")
        shutil.copytree(self.t.root, copied, symlinks=True)
        self.assertNotEqual(ws.checkout(copied), ws.checkout(self.t.root))
        # Even under the old name a copy has its own identity.
        before = ws.checkout(self.t.root)
        self.t.root.rename(self.t.root.with_name("away"))
        copied.rename(self.t.root)
        self.assertNotEqual(ws.checkout(self.t.root), before)

    def test_anchor_names_an_untracked_file(self):
        t = self.t
        t.file("notes/draft.txt", "text")
        self.assertIn("notes/draft.txt", t.cli("lite", "--anchor", t.base, code=2))


if __name__ == "__main__":
    unittest.main()
