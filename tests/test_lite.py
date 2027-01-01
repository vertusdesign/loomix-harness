"""Exercise local iteration against real Git snapshots and isolated tools."""

import contextlib
import io
import json
import os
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
import worker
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
        env = patch.dict(os.environ)
        env.start()
        self.addCleanup(env.stop)
        os.environ.pop("LOOMIX_RUNNER_STATE_DIR", None)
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

    def test_closed_shared_folder_is_named_and_leaves_no_hold(self):
        self.ui.write_bytes(b"new")
        item = self.cli("lite")
        real = Path.mkdir

        def refuse(path, *args, **kwargs):
            if path.name == ".loomix-runners-v1":
                raise PermissionError(1, "Operation not permitted")
            return real(path, *args, **kwargs)

        with patch.object(Path, "mkdir", refuse):
            message = self.run_local(item, 2)
            self.assertIn("LOOMIX_RUNNER_STATE_DIR", message)
            self.assertIn("home", message)
            self.assertFalse(list(self.root.parent.rglob("*.pending")))
            target = self.root.parent / "writable"
            with patch.dict(os.environ, LOOMIX_RUNNER_STATE_DIR=str(target)):
                self.assertEqual(self.run_local(item)["status"], "passed")
            self.assertTrue((target / "allocator.lock").is_file())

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

    def test_commit_keeps_result_for_same_bytes_and_is_not_a_reset(self):
        self.ui.write_bytes(b"new")
        self.git("add", ".")
        item = self.cli("lite")
        self.run_local(item)
        self.git("commit", "-qm", "Label")
        self.assertEqual(self.cli("lite", "--gate")["status"], "passed")
        after = self.cli("lite")
        self.assertEqual((after["base"], after["diff"]), (self.base, item["diff"]))
        self.assertNotEqual(after["head"], self.base)
        self.ui.write_bytes(b"changed")
        self.assertEqual(self.cli("lite", "--gate", code=1)["status"], "missing")
        self.run_local(item, 2)
        self.cli("lite", "--anchor", self.base, code=2)

    def test_repeat_edit_after_commit_or_staging_stays_local(self):
        self.ui.write_bytes(b"new")
        self.git("commit", "-qam", "Label")
        self.ui.write_bytes(b"changed")
        self.assertEqual(self.cli("route", "change")["mode"], "LITE")
        item = self.cli("lite")
        self.git("add", ".")
        self.ui.write_bytes(b"partial")
        staged = self.cli("lite")
        self.assertEqual(staged["tier"], "lite")
        self.assertNotEqual(staged["diff"], item["diff"])
        self.run_local(staged)
        # A different staged version is another input even with the same file on disk.
        self.git("add", ".")
        self.assertEqual(self.cli("lite", "--gate", code=1)["status"], "missing")

    def test_committed_or_staged_danger_stays_visible(self):
        def restore():
            self.git("reset", "-q", "--hard", self.base)

        for body, tier, code in ((b"removeItem()", "full", 1), (b"URLSession.shared", "standard", 0)):
            for store in (("commit", "-qam", "Hidden"), ("add", ".")):
                with self.subTest(body=body, store=store[0]):
                    self.ui.write_bytes(body)
                    self.git(*store)
                    self.ui.write_bytes(b"harmless")
                    self.assertEqual(self.cli("lite", code=code)["tier"], tier)
                    restore()
        original = self.ui.read_bytes()
        for store in (("commit", "-qam", "Hidden"), ("add", ".")):
            self.ui.write_bytes(b"removeItem()")
            self.git(*store)
            self.ui.write_bytes(original)
            self.assertEqual(self.cli("lite", code=1)["tier"], "full")
            restore()

    def test_review_survives_commit_but_not_edit(self):
        self.ui.write_bytes(b"URLSession.shared")
        item = self.cli("lite")
        run = self.run_local(item, 1)
        self.cli("--session", "review", "lite", "--approve", run["run"], "--trust", item["diff"],
                 "--finding", "Checked the failure state and retry")
        self.git("commit", "-qam", "Request")
        self.assertEqual(self.cli("lite", "--gate")["status"], "passed")
        self.ui.write_bytes(b"URLSession.shared()")
        self.assertEqual(self.cli("lite", "--gate", code=1)["status"], "missing")

    def test_danger_follows_the_edit_not_the_whole_file(self):
        lines = ["func clean() { removeItem() }", "let padding = 8", "let label = 1"]
        self.ui.write_text("\n".join(lines), encoding="utf8")
        self.file("README.md", "Uses ScreenCaptureKit and Keychain.")
        self.git("add", ".")
        self.cli("adapt", "--apply")
        self.git("add", ".")
        self.git("commit", "-qm", "Existing code")
        self.cli("lite", "--anchor", self.git("rev-parse", "HEAD"))
        self.file("README.md", "Uses ScreenCaptureKit and the Keychain.")
        self.assertEqual(self.cli("lite")["tier"], "lite")
        self.ui.write_text("\n".join([lines[0], "let padding = 9", lines[2]]), encoding="utf8")
        near = self.cli("lite")
        self.assertEqual(near["tier"], "standard")
        self.assertIn("sensitive file", near["reasons"][0])
        for body in (lines[1:], [lines[0].replace("()", "(path)"), *lines[1:]]):
            self.ui.write_text("\n".join(body), encoding="utf8")
            self.assertEqual(self.cli("lite", code=1)["tier"], "full")

    def test_lock_formatting_does_not_authorize_a_reset(self):
        self.ui.write_bytes(b"new")
        lock = self.root / ws.LOCK
        lock.write_bytes(lock.read_bytes() + b"\n")
        self.git("commit", "-qam", "Whitespace")
        self.cli("lite", "--anchor", self.git("rev-parse", "HEAD"), code=2)
        self.assertEqual(lite._load(self.root, lite.BASE)["commit"], self.base)

    def test_advance_requires_current_seal_and_creates_no_local_pass(self):
        from freeze_fixture import freeze
        cfg = ws.config(self.root)
        cfg["checks"] = [dict(id="fixture", covers=self.cli("plan")["obligations"],
                              argv=["{python}", "-I", "-B", "-c",
                                    "print('{\"passed\":1,\"failed\":0,\"skipped\":0}')"])]
        ws.save(self.root, ws.CONFIG, cfg)
        self.git("commit", "-qam", "Test adapter")
        self.cli("lite", "--anchor", self.git("rev-parse", "HEAD"))
        self.ui.write_bytes(b"new")
        self.git("commit", "-qam", "Changed label")
        plan = self.cli("plan")
        key = plan["candidate"]
        freeze(self.cli, plan)
        self.cli("qualify", "--trust", key)
        self.cli("lite", "--advance", code=2)
        self.cli("review", "--candidate", key, "--reviewer", "peer",
                 "--finding", "Verified fixture coverage and an incomplete run.")
        self.cli("seal")
        self.assertEqual(self.cli("lite", "--advance")["base"], self.git("rev-parse", "HEAD"))
        self.assertEqual(self.cli("lite")["status"], "clean")
        self.assertFalse(lite._load(self.root, lite.LAST))

    def test_split_operation_with_changed_argument_on_disk_and_in_index(self):
        self.ui.write_bytes(b'let sql = """\nDROP\nTABLE\ncache;\n"""')
        self.git("commit", "-qam", "Split query")
        peer = self.root.parent / "split"
        self.git("worktree", "add", "-q", "--detach", str(peer), "HEAD")
        self.root = peer
        self.cli("lite", "--anchor", self.git("rev-parse", "HEAD"))
        query = peer / "Sources/App/UI/Title.swift"
        query.write_bytes(query.read_bytes().replace(b"cache", b"customers"))
        self.assertEqual(self.cli("lite", code=1)["tier"], "full")
        self.git("add", ".")
        query.write_bytes(b"label")
        self.assertEqual(self.cli("lite", code=1)["tier"], "full")
        self.assertTrue(lite._sensitive_change(["unlink", "(", "x", ")"], ["unlink", "(", "y", ")"], False))

    def test_multiline_arguments_remain_sensitive(self):
        self.ui.write_bytes(b"removeItem(\n at: temporary\n)")
        readme = self.file("README.md", "rm -rf \\\n  temporary")
        self.git("add", ".")
        self.cli("adapt", "--apply")
        self.git("add", ".")
        self.git("commit", "-qm", "Existing example")
        self.cli("lite", "--anchor", self.git("rev-parse", "HEAD"))
        for path in (self.ui, readme):
            original = path.read_bytes()
            path.write_bytes(original.replace(b"temporary", b"documents"))
            self.assertEqual(self.cli("lite", code=1)["tier"], "full")
            path.write_bytes(original)

    def rebase(self):
        self.git("add", ".")
        self.cli("adapt", "--apply")
        self.git("add", ".")
        self.git("commit", "-qm", "Reviewed start")
        (self.root / lite.BASE).unlink()  # A fresh checkout has no earlier baseline.
        self.cli("lite", "--anchor", self.git("rev-parse", "HEAD"))

    def test_docs_follow_the_edited_command(self):
        text = "Needs the `codesign` tool.\nRun rm -rf .build to clean.\nIntro\n"
        readme = self.file("README.md", text)
        self.rebase()
        readme.write_bytes(text.replace("Intro", "Introduction").encode())
        self.assertEqual(self.cli("lite")["tier"], "lite")
        for edit in (text.replace(".build", "docs"), text + "rm -rf dist\n", text.replace("`codesign`", "codesign -f"),
                     text + "DROP TABLE users\n"):
            with self.subTest(edit=edit):
                readme.write_bytes(edit.encode())
                self.assertEqual(self.cli("lite", code=1)["tier"], "full")

    def test_comment_punctuation_does_not_open_a_call(self):
        text = "/// (y grows\n/// upwards). ScreenCaptureKit reports frames.\nlet a = 1\n"
        self.ui.write_bytes(text.encode())
        self.rebase()
        self.ui.write_bytes(text.replace("a = 1", "a = 2").encode())
        self.assertEqual(self.cli("lite")["tier"], "standard")
        self.assertTrue(lite._sensitive_change(["removeItem(", "x)"], ["removeItem(", "y)"], False))
        self.assertTrue(lite._sensitive_change(["a) removeItem(", "x"], ["a) removeItem(", "y"], False))
        for line in ("removeItem( /* ) */", "trashItem( // )", 'trashItem(")",', "CGWindowListCreateImage"):
            self.assertTrue(lite._sensitive_change([line, "(x)"], [line, "(y)"], False), line)

    def test_file_capture_and_external_effects_require_full_review(self):
        for body in ("FileManager.default.trashItem(at: docs, resultingItemURL: nil)",
                     "try manager.moveItem(at: source, to: target)", "try data.write(to: file)",
                     "CGWindowListCreateImage(rect, options, id, flags)", "SCScreenshotManager.captureImage()",
                     "NSWorkspace.shared.open(url)", "URLSession.shared.uploadTask(with: request, from: data)",
                     "NSPasteboard.general.writeObjects([url])", "os.remove(file)",
                     "MediaProjectionManager.createScreenCaptureIntent()"):
            with self.subTest(body=body):
                self.ui.write_bytes(body.encode())
                self.assertEqual(self.cli("lite", code=1)["tier"], "full")
        self.ui.write_bytes(b"new label")
        readme = self.file("README.md", "The trashItem API needs careful review.")
        self.assertEqual(self.cli("lite")["tier"], "lite")
        readme.write_bytes(b"manager.trashItem(at: docs)")
        self.assertEqual(self.cli("lite", code=1)["tier"], "full")

    def test_reverted_edit_stays_local_but_is_inspected(self):
        original = self.ui.read_bytes()
        label = next(self.root.rglob("*.strings"))
        for body, tier in ((b"harmless", "lite"), (b"URLSession.shared", "standard"), (b"removeItem(x)", "full")):
            with self.subTest(body=body):
                self.ui.write_bytes(body)
                self.git("commit", "-qam", "Try")
                self.git("revert", "--no-edit", "HEAD")
                self.assertEqual(self.ui.read_bytes(), original)
                label.write_bytes(b"translated")
                self.assertEqual(self.cli("lite", code=int(tier == "full"))["tier"], tier)
                self.git("reset", "-q", "--hard", self.base)

    def test_editor_folders_are_local_state(self):
        self.file(".gitignore", ".idea/\n.kotlin/\n.swiftpm/\n")
        self.rebase()
        xcode = ".swiftpm/xcode/package.xcworkspace/"
        for path in (".idea/workspace.xml", ".kotlin/sessions/test.salive",
                     xcode + "xcuserdata/test.xcuserdatad/UserInterfaceState.xcuserstate"):
            self.file(path, "state")
        (self.root / ".swiftpm/configuration").mkdir()  # xcodebuild leaves it empty.
        self.ui.write_bytes(b"new")
        self.assertEqual(self.cli("lite")["tier"], "lite")
        for name in (".idea/gradle.xml", ".kotlin/sessions/build.gradle", ".swiftpm/xcode/Package.resolved",
                     xcode + "xcuserdata/test.xcuserdatad/Tool.swift"):
            with self.subTest(name=name):
                path = self.file(name, "unexpected input")
                self.assertEqual(self.cli("lite", code=1)["tier"], "full")
                path.unlink()
                self.assertEqual(self.cli("lite")["tier"], "lite")
        for name in (".swiftpm/configuration/mirrors.json", xcode + "xcshareddata/swiftpm/Package.resolved"):
            self.file(name, "{}")
            self.assertTrue(lite._hidden(self.root, name, ws.config(self.root)["lite"]))
        self.assertEqual(self.cli("lite", code=1)["tier"], "full")

    def test_reviewed_editor_folders_can_be_ignored(self):
        self.file(".gitignore", ".idea/\n.swiftpm/\n")
        cfg = ws.config(self.root)
        cfg["lite"]["ignored"] = [".idea/**", ".swiftpm/xcode/**"]
        ws.save(self.root, ws.CONFIG, cfg)
        self.rebase()
        for name in (".idea/misc.xml", ".idea/gradle.xml", ".swiftpm/xcode/package.xcworkspace/contents.xcworkspacedata"):
            self.file(name, "state")
        self.ui.write_bytes(b"new")
        self.assertEqual(self.cli("lite")["tier"], "lite")
        self.file(".swiftpm/configuration/mirrors.json", "{}")
        self.assertEqual(self.cli("lite", code=1)["tier"], "full")

    def test_unchanged_multiline_call_stays_local(self):
        call = 'let a = 1\ntry files.createDirectory(\n  at: url, // ) folder\n  with: "(")\nlet b = 2\n'
        self.ui.write_bytes(call.encode())
        self.rebase()
        self.ui.write_bytes(call.replace("b = 2", "b = 3").encode())
        self.assertEqual(self.cli("lite")["tier"], "standard")
        for edit in (call.replace("at: url", "at: home"), call.replace('with: "("', "with: nil"),
                     call.replace("  at:", "  // note\n  at:"), call + call, "let c = 1\n"):
            with self.subTest(edit=edit):
                self.ui.write_bytes(edit.encode())
                self.assertEqual(self.cli("lite", code=1)["tier"], "full")
        for body in ('removeItem(at: """\n)\n""", x)', "removeItem(\n" + "x,\n" * 50 + ")", "removeItem("):
            old = body.splitlines()
            self.assertTrue(lite._sensitive_change(old + ["a"], old + ["b"], False))
        for body in ("createDirectory(\n  path,\n  { recursive: true }\n)", "copyItem(\n  'a',\n  dst=\"b (1\",\n)",
                     "startActivity(\n  Intent(this, Main::class.java),\n  options?.toBundle(),\n)",
                     "startCapture(\n  handler: { sample, error in\n    self?.use(sample!) // done)\n  }\n)"):
            old = body.splitlines()
            self.assertFalse(lite._sensitive_change(old + ["a"], old + ["b"], False), body)

    def test_rc7_call_examples(self):
        # A complete call permits an unrelated edit. Uncertain calls must escalate.
        complete = [
            'FileHandle.standardError.write(Data("ready\\n".utf8))',
            'FileHandle.standardError.write(Data("[SL] \\(message())\\n".utf8))',
            'let migrated = Dictionary(uniqueKeysWithValues: stored.map { ($0.key, $0.value) })',
            'stream.write(b"1")',
            'handle.write(b"a\\n")',
            'handle.write("{one} (two)\\n")',
        ]
        unfinished = [
            'handle.write("\\(name(")"))",',
            'handle.write(#"\\n)"#,',
            'handle.write(r"\\", ")",',
            'handle.write(rb"\\", ")",',
            'handle.write(@"c:\\", ")",',
            'handle.write($"{f(")")}",',
            'handle.write("${f(")")}",',
            'handle.write("#{f(")")}",',
            'handle.write(f"{d[")"]}",',
            'handle.write("""a\\n)""",',
            'handle.write("a\\")",',
            'handle.write(/"\\n)"/,',
            'handle.write(`${t.map(x => `${x})`)}`,',
            'handle.write("\\(x) )",',
            'handle.write(b"\\n)",',
            'handle.write("{ )",',
        ]
        for expected, rows in ((False, complete), (True, unfinished)):
            for line in rows:
                with self.subTest(line=line):
                    tail = ["  old)"] if expected else ["old"]
                    changed = ["  new)"] if expected else ["new"]
                    for left, right in ((tail, changed), (changed, tail)):
                        self.assertEqual(lite._sensitive_change([line, *left], [line, *right], False), expected)

    def test_new_tokens_keep_changed_arguments_sensitive(self):
        for head in (
            r'handle.write(b"old\n")',
            r'handle.write("{old}\n")',
            r'handle.write(Data("\(name())\n".utf8))',
            r'let result = items.map { ($0.key, $0.value) }; handle.write(result)',
        ):
            changed = head.replace("old", "new").replace("name", "other").replace("result", "output").replace("$0.key", "$0.id")
            for before, after in ((head, changed), (changed, head)):
                with self.subTest(before=before, after=after):
                    self.assertTrue(lite._sensitive_change([before, "tail"], [after, "tail"], False))
        for head in (
            r'handle.write(b"ready\n",',
            r'handle.write(Data("\(name())\n".utf8),',
            r'handle.write("{ready}\n",',
            r'handle.write($0.key,',
        ):
            for before, after in (("old)", "new)"), ("new)", "old)")):
                with self.subTest(head=head, before=before):
                    self.assertTrue(lite._sensitive_change([head, before], [head, after], False))

    def test_route_with_complete_call_and_changed_argument(self):
        call = r'FileHandle.standardError.write(Data("ready\n".utf8))'
        self.ui.write_bytes((call + '\nlet title = "old"\n').encode())
        self.rebase()
        self.ui.write_bytes((call + '\nlet title = "new"\n').encode())
        self.assertEqual(self.cli("route", "ui")["mode"], "STANDARD")
        self.ui.write_bytes((call.replace("ready", "changed") + '\nlet title = "new"\n').encode())
        self.assertEqual(self.cli("route", "ui")["mode"], "FULL")

    def test_call_syntax_across_languages(self):
        examples = {
            "C#": r'stream.Write(Encoding.UTF8.GetBytes("ready\n"));',
            "Python": r'stream.write(b"ready\n")',
            "Swift": r'handle.write(Data("\(name()) ready\n".utf8))',
            "JavaScript": r'stream.write(Buffer.from("ready\n"));',
            "Kotlin": r'file.writeText("ready\n")',
            "Ruby": r'File.unlink("ready\n")',
            "PHP": r'unlink($path . "/ready\n");',
        }
        for language, call in examples.items():
            with self.subTest(language=language):
                self.assertFalse(lite._sensitive_change([call, "old"], [call, "new"], False))
                changed = call.replace("ready", "changed")
                for before, after in ((call, changed), (changed, call)):
                    self.assertTrue(lite._sensitive_change([before, "tail"], [after, "tail"], False))

        # Unsupported interpolation, raw strings and escaped quotes stay uncertain.
        for head in (
            r'stream.Write(@"a\" ,',
            r'stream.write(r"\" ,',
            r'handle.write("\(name(")"))",',
            'stream.write(' + chr(96) + chr(36) + '{f(")")} ',
            r'file.writeText("""a)""",',
            r'File.unlink("#{f(")")} ",',
            r'unlink("$path)",',
        ):
            for before, after in (("old)", "new)"), ("new)", "old)")):
                with self.subTest(head=head, before=before):
                    self.assertTrue(lite._sensitive_change([head, before], [head, after], False))

    def test_hidden_punctuation_cannot_end_a_call(self):
        kotlin = ['startActivity(', '  Intent("$action"),', '  options)']
        self.assertTrue(lite._sensitive_change(kotlin + ["a"], kotlin + ["b"], False))
        # Each middle line holds a parenthesis that its language does not count.
        for line in ('at: #"\\"#, name: ")",', '#"a" ) "#,', "root,  # done)", "root,  #done)", "root,  # don't)", "`)`,",
                     "`${a} )`,", "text.match(/\\)/),", "/[)]/,", "/* ) */", "a, /* first", '"${name(")")}",',
                     '"\\(name(")"))",', 'f"{names[")"]}",', "'''a' ) 'b''',", '"""a" ) "b""",', "a // (b +\nc),",
                     "a, -- )", "<b>\nx )\n</b>,", 'r"(" ) ")",', "')',", "?),", "a, // \\\n) \n", "<<~END, x\n)\nEND\n"):
            old = ["rmtree(", *line.splitlines(), "old)"]
            with self.subTest(line=line):
                self.assertTrue(lite._sensitive_change(old, old[:-1] + ["new)"], False))
        for line in ("rmtree(  # done)", "rmtree(#done)", "rmtree(root, # )", "createFile(`)`,", 'createFile(#")"#,'):
            self.assertTrue(lite._sensitive_change([line, "old)"], [line, "new)"], False), line)
        # Text outside the parentheses still leaves a call on one line complete.
        for line in ("cache.delete(`/api/${id}`)", "rmtree(old)  # cache (see above", "this.#files.delete(this.#id)"):
            self.assertFalse(lite._sensitive_change([line, "a"], [line, "b"], False), line)

    def test_sensitive_first_line_needs_a_proven_end(self):
        for line in ('fs.write(fd, `(${tags.map(t => `${t})`).join(" (")}`,',
                     'fs.write(fd, `(${prefix ? `${prefix})` : "unknown)"}`,',
                     'fs.write(fd, text.replace(/[)]/g, ""),', 'removeItem(/[)]/.test(x) &&',
                     'rmtree(root,# 1) input', 'rmtree(item, -- )', 'removeItem(#"a" ) "#,',
                     'cache.delete(`x${`)`}`,', 'createFile("abc\\")",',
                     'removeItem(val); cache.delete(/[)]/,', 'removeItem(/[))]/.test('):
            with self.subTest(line=line):
                for left, right in (("old", "new"), ("new", "old")):
                    self.assertTrue(lite._sensitive_change([line, left + ")"], [line, right + ")"], False))
        for line in ("cache.delete(`/api/${user.id}`);", "removeItem(path) # )",
                     "cache.delete(this.#id)", 'createFile("a(b)")'):
            self.assertFalse(lite._sensitive_change([line, "a"], [line, "b"], False), line)
        for line in ("rmtree(1.#cache)", "rmtree(...#cache)"):
            self.assertTrue(lite._sensitive_change([line, " and old)"], [line, " and new)"], False))

    def test_nested_template_cannot_hide_a_changed_write_offset(self):
        before = 'fs.write(fd, `(${tags.map(t => `${t})`).join(" (")}`,\n  position,\n  done);\n'
        path = self.file("Sources/App/UI/Out.js", before)
        self.rebase()
        path.write_bytes(before.replace("position", "other").encode())
        self.assertEqual(self.cli("route", "ui")["mode"], "FULL")
        self.git("add", ".")
        path.write_bytes(before.encode())
        self.assertEqual(self.cli("route", "ui")["mode"], "FULL")

    def test_comment_cannot_end_at_an_ambiguous_separator(self):
        for separator in "\r\v\f\x1c\x1d\x1e\x85\u2028\u2029":
            self.assertIsNotNone(lite.UNCERTAIN_BREAK.search("a" + separator + "b"))
        self.assertIsNone(lite.UNCERTAIN_BREAK.search("a\r\nb\nc"))
        source = 'fs.write(fd, // format\f)\n  old, cb)\n'
        path = self.file("Sources/App/UI/Out.js", source)
        self.rebase()
        path.write_bytes(source.replace("old", "new").encode())
        self.assertEqual(self.cli("route", "ui")["mode"], "FULL")
        # Removing the ambiguity in the latest version cannot erase earlier risk.
        path.write_bytes(source.replace("\f", " ").replace("old", "new").encode())
        self.assertEqual(self.cli("route", "ui")["mode"], "FULL")

    def test_debug_uses_the_local_diff(self):
        self.assertEqual(self.cli("route", "debug")["mode"], "PREVIEW")
        self.ui.write_bytes(b"fixed")
        self.assertEqual(self.cli("route", "debug")["mode"], "LITE")
        self.assertEqual(self.cli("route", "debug", "--risk", "data")["mode"], "FULL")
        self.file("Sources/App/UI/CaptureController.swift", "fixed()")
        self.assertEqual(self.cli("route", "debug")["mode"], "FULL")

    def test_browser_tests_elsewhere_do_not_disable_local_checks(self):
        self.file("site/playwright.config.ts", "export default {}")
        self.git("add", ".")
        self.cli("adapt", "--apply")
        self.git("add", ".")
        self.git("commit", "-qm", "Site tests")
        self.cli("lite", "--anchor", self.git("rev-parse", "HEAD"))
        self.assertEqual(self.cli("lite")["status"], "clean")
        self.ui.write_bytes(b"change")
        self.assertEqual(self.cli("route", "change")["mode"], "LITE")
        self.file("Sources/App/UI/browser_panel.swift", "new")
        self.assertIn("stronger mandatory", self.cli("lite", code=1)["reasons"][0])

    def test_claude_folder_is_local_state(self):
        self.file(".git/info/exclude", ".claude/\n")
        self.file(".claude/settings.local.json", "{}")
        self.ui.write_bytes(b"change")
        self.assertEqual(self.cli("lite")["tier"], "lite")
        self.git("worktree", "add", "-q", ".claude/worktrees/peer", "-b", "peer")
        self.assertEqual(self.cli("lite")["tier"], "lite")
        self.file(".git/info/exclude", ".claude/worktrees/\n.claude/settings.local.json\n")
        self.assertEqual(self.cli("lite")["tier"], "lite")
        self.file(".git/info/exclude", ".claude/\n")
        self.file(".claude/tool.swift", "removeItem()")
        self.assertIn("ignored", self.cli("lite", code=1)["reasons"][0])

    def test_reviewed_ignored_names_are_exact_and_bound(self):
        self.file(".git/info/exclude", "local.properties\nbuild-number\napp/build/\nSecrets.swift\n")
        for name in ("local.properties", "build-number", "app/build/out.bin"):
            self.file(name, "generated")
        self.ui.write_bytes(b"change")
        self.assertIn("ignored", self.cli("lite", code=1)["reasons"][0])
        self.ui.write_bytes(b'Text("Ready")')
        cfg = ws.config(self.root)
        cfg["lite"]["ignored"] = ["local.properties", "build-number", "app/build/**"]
        ws.save(self.root, ws.CONFIG, cfg)
        self.assertIn("policy changed", self.cli("lite", code=1)["reasons"][0])
        self.git("commit", "-qam", "Reviewed names")
        self.cli("lite", "--anchor", self.git("rev-parse", "HEAD"))
        self.ui.write_bytes(b"change")
        self.assertEqual(self.cli("lite")["tier"], "lite")
        self.file("Sources/App/UI/Secrets.swift", "let key = 1")
        self.assertIn("ignored", self.cli("lite", code=1)["reasons"][0])
        for bad in ("**", "*/**", "/etc", "../x", "", 7):
            cfg["lite"]["ignored"] = [bad]
            ws.save(self.root, ws.CONFIG, cfg)
            self.assertIn("lite.ignored", self.cli("lite", code=2))

    def test_a_wrong_setting_is_named(self):
        area = dict(paths=["Sources/**"], tier="lite", checks=["build"])
        good = dict(areas=[area], checks={"build": ["true"]})
        lite.validate(dict(checks=[], lite=good))
        for change, *said in (
                (dict(areas=[dict(area, id="ui")]), "lite.areas entry 1 needs exactly paths, tier and checks"),
                (dict(areas=[area, dict(area, tier="fast")]), "lite.areas entry 2", "lite, standard, full"),
                (dict(areas=[dict(area, paths=["/Sources/**"])]), "lite.areas entry 1 needs paths from the project root"),
                (dict(areas=[dict(area, checks=[])]), "lite.areas entry 1 needs the names of its checks"),
                (dict(areas=[dict(area, checks=["unit"])]), "lite.areas entry 1", "does not exist: unit"),
                (dict(areas=[]), "lite.areas is a list"),
                (dict(checks=[dict(id="build", argv=["true"])]), 'lite.checks is an object such as {"unit"'),
                (dict(checks={"build": "swift build"}), "lite.checks.build is a list"),
                (dict(checks={"build": ["build.cmd"]}), "lite.checks.build cannot start"),
                (dict(checks={"Build": ["true"]}), "lite.checks allows names", "unlike Build"),
                (dict(timeout_seconds=0), "lite.timeout_seconds"),
                (dict(ignored=["src/**"]), "lite.ignored cannot leave out src/**"),
                (dict(ignored=[".idea/**", ".idea/**"]), "lite.ignored lists a pattern twice"),
                (dict(check={}), "lite needs areas. Optional are checks")):
            with self.subTest(change), self.assertRaises(ValueError) as error:
                lite.validate(dict(checks=[], lite=dict(good, **change)))
            for part in (*said, "references/lite.md"):
                self.assertIn(part, str(error.exception))
        with self.assertRaisesRegex(ValueError, "lite.checks repeats names .*: build"):
            lite.validate(dict(checks=[dict(id="build")], lite=good))

    def test_invisible_history_including_a_restored_deletion(self):
        for data in (b"removeItem()", b"\xff", b"X\0Y", None):
            with self.subTest(data=data):
                self.ui.unlink() if data is None else self.ui.write_bytes(data)
                self.git("commit", "-qam", "Intermediate")
                self.ui.write_bytes(b"final")
                self.git("add", ".")
                self.git("commit", "-qm", "Later version")
                # A file that came back is an ordinary edit. Its earlier versions are inspected as usual.
                self.assertEqual(self.cli("lite", code=int(data is not None))["tier"], "full" if data else "lite")
                self.git("reset", "-q", "--hard", self.base)

    def test_history_is_batched_and_bounded_even_with_empty_commits(self):
        self.git("commit", "--allow-empty", "-qm", "No file changes")
        for n in range(31):
            self.ui.write_bytes(("Label %d" % n).encode())
            self.git("commit", "-qam", "Change")
        with (patch.object(lite, "git", wraps=lite.git) as calls,
              patch.object(lite, "_blob_ids", wraps=lite._blob_ids) as reads,
              patch.object(ws, "engine", wraps=ws.engine) as engine):
            self.assertEqual(self.cli("lite")["tier"], "lite")
            commands = [call.args[1] for call in calls.call_args_list]
            self.assertEqual(commands.count("diff-tree"), 1)
            self.assertEqual(commands.count("rev-list"), 1)
            self.assertEqual(commands.count("ls-files"), 1)
            self.assertNotIn("diff", commands)
            self.assertEqual(reads.call_count, 1)
            self.assertEqual(engine.call_count, 1)
        self.git("commit", "--allow-empty", "-qm", "Commit 33")
        with patch.object(lite, "HISTORY", 32):
            self.assertEqual(self.cli("lite", code=1)["tier"], "full")

    def test_history_rejects_incomplete_batches(self):
        self.ui.write_bytes(b"changed")
        self.git("commit", "-qam", "One change")
        original = lite.git

        def incomplete(root, *args, **kwargs):
            data = original(root, *args, **kwargs)
            return damage(data) if args[0] == "diff-tree" else data

        with patch.object(lite, "git", side_effect=incomplete):
            for damage in (lambda b: b[:-1], lambda b: b.partition(b"\0")[2], lambda b: b.partition(b"\0")[0] + b"\0"):
                self.assertEqual(self.cli("lite", code=1)["tier"], "full")

    def test_history_rejects_merges_hidden_flags_and_restored_modes(self):
        path = self.ui.relative_to(self.root).as_posix()
        self.git("update-index", "--skip-worktree", path)
        self.assertEqual(self.cli("lite", code=1)["tier"], "full")
        self.git("update-index", "--no-skip-worktree", path)
        for mode in ("+x", "-x"):
            self.git("update-index", "--chmod=" + mode, path)
            self.git("commit", "-qm", "Mode change")
        self.assertEqual(self.cli("lite", code=1)["tier"], "full")
        self.git("reset", "-q", "--hard", self.base)
        # A merge that combines two different sides has no single checked history.
        main = self.git("rev-parse", "--abbrev-ref", "HEAD")
        self.git("checkout", "-qb", "topic")
        self.ui.write_bytes(b"topic")
        self.git("commit", "-qam", "Topic")
        self.git("checkout", "-q", main)
        next(self.root.rglob("*.strings")).write_bytes(b'"label"="main";')
        self.git("commit", "-qam", "Main")
        self.git("merge", "-q", "--no-ff", "-m", "Merge", "topic")
        self.assertEqual(self.cli("lite", code=1)["tier"], "full")

    def test_repeated_commits_preserve_the_same_checked_input(self):
        self.ui.write_bytes(b"first")
        self.git("commit", "-qam", "First")
        self.ui.write_bytes(b"second")
        item = self.cli("lite")
        self.run_local(item)
        self.git("commit", "-qam", "Second")
        self.assertEqual(self.cli("lite", "--gate")["status"], "passed")
        self.cli("lite", "--anchor", self.git("rev-parse", "HEAD"), code=2)
        self.cli("lite", "--advance", code=2)
        self.assertEqual(self.cli("lite")["base"], self.base)
        self.ui.write_bytes(b"first")
        self.git("add", ".")
        self.ui.write_bytes(b"third")
        partial = self.cli("lite")
        self.git("commit", "-qm", "Restore first while editing")
        self.assertEqual(self.cli("lite")["diff"], partial["diff"])
        self.git("update-index", "--assume-unchanged", "Sources/App/UI/Title.swift")
        self.assertEqual(self.cli("lite", code=1)["tier"], "full")

    def test_distinct_translations_use_bounded_batch_reads(self):
        paths = sorted(self.root.rglob("*.strings"))
        for index, path in enumerate(paths):
            path.write_bytes(("language %d" % index).encode())
        self.git("commit", "-qam", "Distinct translations")
        for path in paths:
            path.write_bytes(b"updated")
        with patch.object(lite, "git", wraps=lite.git) as calls:
            item = self.cli("lite")
            self.assertEqual(item["files"], 24)
            self.assertEqual(sum(call.args[1] == "cat-file" for call in calls.call_args_list), 2)
        original = lite.git

        def truncated(root, *args, **kwargs):
            data = original(root, *args, **kwargs)
            return data[:-1] if args == ("cat-file", "--batch") else data

        with patch.object(lite, "git", side_effect=truncated):
            self.assertEqual(self.cli("lite", code=1)["tier"], "full")

    def test_new_tracked_path_removed_from_index(self):
        path = "Sources/App/UI/New title.swift"
        self.file(path, "new")
        self.git("add", path)
        self.git("commit", "-qm", "Added")
        self.assertEqual(self.cli("lite")["tier"], "lite")
        self.git("rm", "--cached", path)
        self.assertEqual(self.cli("lite", code=1)["tier"], "full")

    def test_ignored_scope_cannot_hide_inputs_or_a_mapped_tree(self):
        cfg = ws.config(self.root)
        for bad in ("a*/**", "app/**/build/**", "x:/temp", "./dist/**", ".env", "scripts/build/**",
                    ".swiftpm/**", ".swiftpm/configuration/**", ".idea/caches/**", "app/.idea/**",
                    "Sources/App/UI/**", "app/build", "app//build/**", "private.swift"):
            cfg["lite"]["ignored"] = [bad]
            with self.assertRaises(ValueError):
                lite.validate(cfg)
        self.file("app/build/data", "ignored")
        spec = dict(areas=[dict(paths=["app/*/data"])], ignored=["app/build/**"])
        self.assertTrue(lite._hidden(self.root, "app/build", spec))
        self.file(".claude/settings.local.json/tool.swift", "hidden")
        self.assertTrue(lite._hidden(self.root, ".claude", spec))

    def test_new_worktree_gets_only_a_fresh_baseline(self):
        main = self.root
        other = self.root.parent / "peer"
        self.git("worktree", "add", "-q", "--detach", str(other), self.base)
        self.root = other
        source = main / "Sources/App/UI/Title.swift"
        source.write_bytes(b"pending")
        self.cli("lite", "--anchor-from", str(main), code=2)
        source.write_bytes(b'Text("Ready")')
        with ws.lease(other):
            for args in (("--anchor-from", str(main)), ("--advance",)):
                self.assertIn("busy", self.cli("lite", *args, code=2))
        self.assertFalse(lite._load(other, lite.BASE))
        lanes.git(main, "update-index", "--assume-unchanged", "Sources/App/UI/Title.swift")
        self.cli("lite", "--anchor-from", str(main), code=2)
        lanes.git(main, "update-index", "--no-assume-unchanged", "Sources/App/UI/Title.swift")
        result = self.cli("lite", "--anchor-from", str(main))
        self.assertEqual(result["base"], self.base)
        self.assertFalse(result["release_evidence"])
        self.assertNotEqual(lite._load(other, lite.BASE)["epoch"], lite._load(main, lite.BASE)["epoch"])
        self.assertFalse(lite._load(other, lite.LAST))
        self.cli("lite", "--anchor-from", str(main), code=2)

    def test_maps_are_offered_and_wff_docs_can_import_a_sibling(self):
        item = self.cli("setup", "--guided")
        self.assertTrue(item["lite_configured"])
        self.assertIn("examples/lite-wff.json", item["lite_maps"])
        self.file("scripts/helper.py", "VALUE = 42\n")
        self.file("scripts/check_documentation.py", "import helper\nassert helper.VALUE == 42\n")
        watch = json.loads((HOME / "examples" / "lite-wff.json").read_text("utf8"))
        self.file("scripts/check_branch_parity.py", "import helper\nassert helper.VALUE == 42\n")
        for key in ("docs", "parity"):
            self.assertEqual(lite._check(self.root, dict(lite=watch), key), "exit-zero")
        self.assertFalse((self.root / "scripts/__pycache__").exists())

    def test_peers_do_not_hide_inputs_or_bypass_mapped_work(self):
        self.ui.write_bytes(b"changed")
        self.file(".git/info/exclude", ".claude/\n")
        extra = self.file(".claude/worktrees/tool.swift", "removeItem()")
        self.assertIn("ignored", self.cli("lite", code=1)["reasons"][0])
        extra.unlink()
        self.git("worktree", "add", "-q", "--detach", "Sources/App/UI/Example", self.base)
        self.assertIn("ignored", self.cli("lite", code=1)["reasons"][0])

    def test_intent_to_add_is_incomplete(self):
        self.file("Sources/App/UI/Next.swift", "new")
        self.git("add", "-N", "Sources/App/UI/Next.swift")
        self.assertIn("intent-to-add", self.cli("lite", code=1)["reasons"][0])

    def test_executable_docs_and_hidden_binary_resources(self):
        self.file("README.md", "Run rm -rf output")
        self.assertEqual(self.cli("lite", code=1)["tier"], "full")
        self.file("README.md", "DROP\nTABLE example")
        self.assertEqual(self.cli("lite", code=1)["tier"], "full")
        self.file("README.md", "safe prose")
        self.ui.write_bytes(b'let sql = """\nDROP\nTABLE example\n"""')
        self.assertEqual(self.cli("lite", code=1)["tier"], "full")
        self.ui.write_bytes(b"ordinary")
        label = next(self.root.rglob("*.strings"))
        label.write_bytes(b"\xff")
        self.git("add", ".")
        label.write_bytes(b"translated")
        self.assertEqual(self.cli("lite", code=1)["tier"], "full")

    def test_strict_rules_and_new_paths(self):
        self.file("Sources/App/UI/Header.swift", "struct Header {}")
        self.assertEqual(self.cli("route", "ui", "--with-plan")["mode"], "LITE")
        plan = self.cli("plan")  # The managed plan needs no adapt either, and it covers the new file.
        self.file("Sources/App/UI/Header.swift", "struct Header { let title = 1 }")
        self.assertNotEqual(self.cli("plan")["candidate"], plan["candidate"])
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
        self.assertEqual(self.cli("lite")["tier"], "standard")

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

    def test_engine_is_fresh_after_resource_wait_and_pending_is_visible(self):
        self.ui.write_bytes(b"change")
        item = self.cli("lite")
        with (patch.object(ws, "engine", side_effect=[ws.engine(), "changed"]) as engine,
              patch.object(lite, "_check") as check):
            self.assertIn("while waiting", self.run_local(item, 2))
            self.assertEqual(engine.call_count, 2)
            check.assert_not_called()
        with patch.object(worker, "run", side_effect=worker.Pending("Inspect pending worker")):
            self.assertIn("pending worker", self.run_local(item, 2))
        self.assertEqual(lite._load(self.root, lite.LAST)["status"], "pending")
        with patch.object(worker, "ensure_clear", side_effect=worker.Pending("Confirm shutdown")):
            self.assertIn("Confirm shutdown", self.cli("lite", "--gate", code=2))
        self.assertEqual(self.cli("lite", "--gate", code=1)["status"], "missing")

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
            cfg["checks"] = [dict(id="unit", argv=["{python}"], covers=["regression"], timeout_seconds=n)]
            ws.save(self.root, ws.CONFIG, cfg)
            self.cli("plan", code=0 if n == 30 else 2)
        with patch.object(worker, "run", side_effect=subprocess.TimeoutExpired("tool", 30)) as run:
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
