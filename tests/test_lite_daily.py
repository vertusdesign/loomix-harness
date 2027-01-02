"""Ordinary daily work must not need the managed cycle. Each relaxed rule keeps its counterexamples."""

import contextlib
import io
import os
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_lite
import lanes
import lite
import workspace as ws

PNG = b"\x89PNG\r\n\x1a\n\0\0\0\rIHDR" + bytes(20)
UI = "Sources/App/UI/"


def _fixture_git(root, *args):
    """Allow only local transfers between the disposable repositories."""
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
    env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", GIT_TERMINAL_PROMPT="0",
               GIT_ALLOW_PROTOCOL="file")
    subprocess.run(["git", *args], cwd=root, env=env, check=True, timeout=30)


class Daily(unittest.TestCase):
    def setUp(self):
        self.t = test_lite.Local()
        self.addCleanup(self.t.doCleanups)
        self.t.setUp()

    def look(self):
        """Return the tier and all reasons."""
        with (patch.object(sys, "argv", ["loomix", "--root", str(self.t.root), "lite"]),
              contextlib.redirect_stdout(io.StringIO()) as out):
            test_lite.loom.main()
        item = test_lite.json.loads(out.getvalue())
        return item["tier"], " | ".join(item["reasons"])

    def expect(self, tier, reason=""):
        found = self.look()
        self.assertEqual(found[0], tier, found)
        self.assertIn(reason, found[1])

    def start(self, *paths, tier="lite", **files):
        """Map more paths, add the files and pin the result as the reviewed start."""
        t = self.t
        if paths:
            cfg = ws.config(t.root)
            cfg["lite"]["areas"].append(dict(paths=list(paths), tier=tier, checks=["build"]))
            ws.save(t.root, ws.CONFIG, cfg)
        for name, data in files.items():
            self.put(name, data)
        t.rebase()
        t.base = t.git("rev-parse", "HEAD")

    def put(self, name, data):
        path = self.t.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data if type(data) is bytes else data.encode())
        return path

    @contextlib.contextmanager
    def case(self, **facts):
        with self.subTest(**facts):
            try:
                yield
            finally:
                self.back()

    def back(self):
        self.t.git("reset", "-q", "--hard", self.t.base)
        self.t.git("clean", "-qfd", "--", "Sources", "Tests", "Resources")

    def test_deleting_or_renaming_a_view_needs_a_review_only(self):
        t = self.t
        self.start(**{UI + "Old.swift": "struct Old {}\n", UI + "Clean.swift": "func a() { cache.removeItem(at: url) }\n"})
        old = t.root / UI / "Old.swift"
        for how in ("disk", "staged", "committed", "renamed"):
            with self.case(how=how):
                if how == "renamed":
                    t.git("mv", UI + "Old.swift", UI + "New.swift")
                else:
                    old.unlink()
                if how in ("staged", "committed"):
                    t.git("add", "-A")
                if how == "committed":
                    t.git("commit", "-qm", "Remove an unused view")
                self.expect("standard", "deleted: " + UI + "Old.swift")
                self.assertIn("build", t.cli("lite")["checks"])
        # One reviewed run is enough, and it stays valid after the same deletion is committed.
        old.unlink()
        item = t.cli("lite")
        run = t.run_local(item, 1)
        t.cli("--session", "review", "lite", "--approve", run["run"], "--trust", item["diff"], "--finding",
              "Searched for the name. Nothing uses this view")
        t.git("commit", "-qam", "Remove an unused view")
        self.assertEqual(t.cli("lite", "--gate")["status"], "passed")

    def test_other_deletions_stay_visible(self):
        t = self.t
        self.start(**{UI + "Clean.swift": "func a() { cache.removeItem(at: url) }\n", UI + "Tool.swift": "struct Tool {}\n"})
        # A safeguard or a destructive call is a sensitive change even if all of it goes away.
        (t.root / UI / "Clean.swift").unlink()
        self.expect("full", "sensitive operation")
        self.back()
        self.put("scripts/other.py", "")
        for name in ("scripts/check.py", "app/src/v3/AndroidManifest.xml", UI + "CaptureController.swift"):
            with self.case(name=name):
                (t.root / name).unlink()
                self.expect("full", name)
        # Only the index forgets the file. It still exists and still takes part in the build.
        t.git("rm", "-q", "--cached", UI + "Tool.swift")
        self.expect("full", "no longer tracked: " + UI + "Tool.swift")
        t.git("commit", "-qm", "Hide")
        self.expect("full", "no longer tracked: " + UI + "Tool.swift")
        self.back()
        t.git("update-index", "--skip-worktree", UI + "Tool.swift")
        (t.root / UI / "Tool.swift").unlink()
        self.expect("full")
        t.git("update-index", "--no-skip-worktree", UI + "Tool.swift")
        self.back()

    def test_a_dangerous_version_between_two_deletions_is_inspected(self):
        t = self.t
        for text, tier in (("struct A {}\n", "lite"), ("func a() { cache.removeItem(at: url) }\n", "full")):
            with self.case(tier=tier):
                self.put(UI + "Brief.swift", text)
                t.git("add", ".")
                t.git("commit", "-qm", "Add")
                t.git("rm", "-q", UI + "Brief.swift")
                t.git("commit", "-qm", "Remove")
                t.ui.write_bytes(b'Text("Done")')
                self.assertEqual(self.look()[0], "standard" if tier == "lite" else tier)

    @unittest.skipIf(os.name == "nt", "Needs a link and an executable bit")
    def test_deleted_links_and_programs_need_the_full_cycle(self):
        t = self.t
        program = self.put(UI + "Tool.swift", "struct Tool {}\n")
        program.chmod(0o755)
        self.start()
        program.unlink()
        self.expect("full", "Tool.swift")

    def test_another_picture_needs_a_person_who_looks_at_it(self):
        t = self.t
        icon = "Resources/Assets.xcassets/Icon.imageset/icon.png"
        self.start("Resources/Assets.xcassets/**", "Sources/App/UI/*", **{icon: PNG})
        # The first file of a new kind changes the project profile once. The refusal says so.
        self.put(icon.replace(".png", ".webp"), b"RIFF\0\0\0\0WEBPVP8 ")
        self.expect("full", "New project features: media. Inspect adapt")
        self.back()
        self.start(**{"Resources/Assets.xcassets/old.webp": b"RIFF\0\0\0\0WEBPVP8 "})
        for name, data in ((icon, PNG + b"1"), (icon.replace(".png", "@2x.png"), PNG),
                           (icon.replace(".png", ".jpg"), b"\xff\xd8\xff\xe0\0"),
                           (icon.replace(".png", ".webp"), b"RIFF\0\0\0\0WEBPVP8 ")):
            with self.case(name=name):
                self.put(name, data)
                self.expect("standard", "picture: " + name)
                t.git("add", ".")
                t.git("commit", "-qm", "Picture")
                self.expect("standard", "picture: " + name)
        (t.root / icon).unlink()
        self.expect("standard", "deleted: " + icon)
        self.back()
        # Anything else under a picture's name, and a picture under another name, is an unknown binary.
        for name, data in ((icon, b"\0program"), (icon, b"\xff\xd8\xff\xe0\0"), (icon, "text"), (icon, b""),
                           (icon.replace(".png", "@2x.png"), b""), (icon.replace(".png", "@2x.png"), "text"),
                           (icon.replace(".png", ".webp"), b"RIFF\0\0\0\0WAVEfmt "),
                           (icon.replace(".png", ".dylib"), PNG), (UI + "Title.swift", PNG)):
            with self.case(name=name, data=data[:8]):
                self.put(name, data)
                self.expect("full", "binary input: " + name)
        # A program that was committed for a while under the name of a picture also counts.
        self.put(icon, b"\0program")
        t.git("commit", "-qam", "Hidden")
        self.put(icon, PNG + b"2")
        self.expect("full", "binary input")
        self.back()
        self.put(icon, PNG + bytes(2 * 1024**2))
        self.expect("full", "larger than 2 MB: " + icon)

    def test_a_bug_fix_can_bring_its_test(self):
        t = self.t
        name = "Tests/AppTests/TitleTests.swift"
        text = "final class TitleTests {\n  func testTitle() {\n    check(title)\n  }\n}\n"
        self.start("Tests/AppTests/*.swift", **{name: text})
        more = text.replace("  }\n}", "  }\n  func testEmpty() {\n    check(empty)\n  }\n}")
        t.ui.write_bytes(b'Text("Fixed")')
        self.put(name, more)
        self.expect("standard", "test: " + name)
        self.put(name, text)
        self.put("Tests/AppTests/EmptyTests.swift", "func testEmpty() {\n  if a { return }\n}\n")
        self.expect("standard", "test: Tests/AppTests/EmptyTests.swift")
        # A new test can still be edited after its first commit.
        t.git("add", ".")
        t.git("commit", "-qm", "Fix with a test")
        self.put("Tests/AppTests/EmptyTests.swift", "func testOther() {\n}\n")
        self.expect("standard", "test: ")
        self.back()
        # Removing, changing, skipping or wrapping an existing test weakens the check itself.
        for edited in (text.replace("    check(title)\n", ""), text.replace("title)", "other)"),
                       text.replace("    check", "    return\n    check"), text.replace("  func", "  @Ignore\n  func"),
                       text.replace("  func", "  /*\n  func").replace("  }\n}", "  }\n  */\n}"),
                       text.replace("    check(title)\n", "    #if os(Linux)\n    check(title)\n    #endif\n"),
                       text.replace("    check", "    if false {\n    check").replace("  }\n}", "    }\n  }\n}")):
            with self.subTest(edited=edited):
                self.put(name, edited)
                self.expect("full", "test code: " + name)
        (t.root / name).unlink()
        self.expect("full", "deleted test")
        self.back()
        for other in ("Tests/AppTests/conftest.py", "Tests/AppTests/SetupTests.swift", "Tests/AppTests/Data.swift",
                      "Tests/Other/MoreTests.swift", "Tests/AppTests/test.mk", "Tests/AppTests/test-list.txt"):
            with self.case(other=other):
                self.put(other, "x")
                self.assertEqual(self.look()[0], "full")

    def test_deleting_a_test_anywhere_needs_the_full_cycle(self):
        names = ["AppTests/TitleTests.swift", UI + "BadgeTests.swift", "web/__tests__/title.test.js",
                 "AppTests/SetupTests.swift", "web/__tests__/config.test.js"]
        self.start("AppTests/**", "web/**", **{name: "check(title)\n" for name in [*names, "web/title.js"]})
        for name in names:
            with self.subTest(name=name):
                (self.t.root / name).unlink()
                self.expect("full", "deleted test")
                self.t.git("checkout", "-q", "--", ".")

    def test_a_wide_map_does_not_open_the_tests(self):
        self.start("Tests/**", "app/**")
        self.put("app/src/test/java/TitleTest.kt", "fun testA() {}\n")
        self.expect("full", "protected")
        self.back()
        self.put("Tests/AppTests/ATests.swift", "func testA() { cache.removeItem(at: url) }\n")
        self.expect("full", "sensitive operation")

    def test_a_screen_with_a_sensitive_name_can_be_mapped_exactly(self):
        names = [UI + name for name in ("LoginView.swift", "RestoreButton.swift")]
        self.start(**{name: 'Text("Ready")\n' for name in names})
        self.put(names[0], 'Text("Welcome")\n')
        self.expect("full", "scope-access: " + names[0] + ". List this exact path in lite.areas")
        self.back()
        self.start(names[0])
        self.put(names[0], 'Text("Welcome")\n')
        self.expect("standard", "scope-access: " + names[0])
        self.put(names[1], 'Text("Again")\n')
        self.expect("full", "scope-recovery: " + names[1])
        self.back()
        self.put(names[0], "SecItemDelete(query)\n")
        self.expect("full", "sensitive operation")

    def test_many_small_commits_keep_the_baseline(self):
        t = self.t
        with patch.object(lite, "HISTORY", 3):
            for n in range(3):
                t.ui.write_bytes(b"Label %d" % n)
                t.git("commit", "-qam", "Label")
            self.expect("lite")
            t.ui.write_bytes(b"One more")
            t.git("commit", "-qam", "Label")
            self.expect("full", "more than 3 commits since the baseline")
        self.assertGreaterEqual(lite.HISTORY, 200)
        self.expect("lite")

    def test_an_integrated_version_can_become_the_baseline(self):
        t = self.t
        remote = t.root.parent / "remote.git"

        def online(*args):  # Loomix itself never contacts a remote.
            _fixture_git(t.root, *args)

        online("clone", "-q", "--bare", str(t.root), str(remote))
        t.git("remote", "add", "origin", str(remote))
        branch = t.git("rev-parse", "--abbrev-ref", "HEAD")
        online("push", "-q", "origin", branch)
        t.git("remote", "set-head", "origin", branch)
        self.put("app/src/v3/AndroidManifest.xml", "<manifest a='1'/>")
        t.git("commit", "-qam", "Reviewed elsewhere")
        head = t.git("rev-parse", "HEAD")
        self.expect("full", "protected")
        # An unpublished commit, and one on another remote branch, are still pending work.
        self.assertIn("git fetch", t.cli("lite", "--anchor", head, code=2))
        online("push", "-q", "origin", "HEAD:topic")
        online("fetch", "-q", "origin")
        self.assertIn("git fetch", t.cli("lite", "--anchor", head, code=2))
        online("push", "-q", "origin", branch)
        online("fetch", "-q", "origin")
        t.ui.write_bytes(b"pending")
        self.assertIn("Commit or restore " + UI + "Title.swift\n", t.cli("lite", "--anchor", head, code=2))
        t.git("checkout", "-q", "--", ".")
        t.cli("lite", "--anchor", head)
        self.expect("clean")
        # A topic branch continues from the integrated version.
        t.git("checkout", "-qb", "topic")
        t.ui.write_bytes(b'Text("Done")')
        t.git("commit", "-qam", "Label")
        self.expect("lite")
        self.assertIn("git fetch", t.cli("lite", "--anchor", t.git("rev-parse", "HEAD"), code=2))

    def test_a_configured_delivery_branch_decides_what_is_integrated(self):
        t = self.t
        head = t.git("rev-parse", "HEAD")
        for ref in ("refs/remotes/origin/main", "refs/remotes/origin/release"):
            t.git("update-ref", ref, head)
        t.git("symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/main")
        t.ui.write_bytes(b"next")
        t.git("commit", "-qam", "Next")
        new = t.git("rev-parse", "HEAD")
        t.git("update-ref", "refs/remotes/origin/main", new)
        self.assertTrue(lite._integrated(t.root, {}, new))
        for policy in ({"delivery": "release"}, {"execution": {"branch": "release"}}):
            self.assertFalse(lite._integrated(t.root, policy, new))
            self.assertTrue(lite._integrated(t.root, policy, head))
        # Without HEAD the usual names still show the main branch.
        t.git("symbolic-ref", "-d", "refs/remotes/origin/HEAD")
        self.assertTrue(lite._integrated(t.root, {}, new))
        t.git("update-ref", "-d", "refs/remotes/origin/main")
        self.assertFalse(lite._integrated(t.root, {}, new))

    def test_only_the_project_itself_shows_what_is_integrated(self):
        t = self.t
        old = t.git("rev-parse", "HEAD")
        t.ui.write_bytes(b"next")
        t.git("commit", "-qam", "Next")
        new = t.git("rev-parse", "HEAD")

        def shown(policy=None, **refs):
            for ref in t.git("for-each-ref", "--format=%(refname)", "refs/remotes").split():
                t.git("update-ref", "--no-deref", "-d", ref)
            for name, target in refs.items():
                ref = "refs/remotes/" + name.replace("__", "/")
                t.git("symbolic-ref", ref, "refs/remotes/" + target) if "/" in target else t.git("update-ref", ref, target)
            return [ref[len("refs/remotes/"):] for ref in lite._integrated(t.root, policy or {}, new)]

        t.git("config", "remote.origin.url", "https://example.invalid/project.git")
        self.assertEqual(shown(origin__main=new), ["origin/main"])
        t.git("config", "remote.fork.url", "https://example.invalid/fork.git")
        self.assertEqual(shown(fork__main=new), [])
        self.assertEqual(shown(origin__topic=old, fork__main=new), [])
        self.assertEqual(shown(origin__main=old, fork__main=new), [])
        self.assertEqual(shown(origin__main=new, fork__main=new), ["fork/main", "origin/main"])
        t.git("config", "--remove-section", "remote.fork")
        # The name of a remote can contain a slash.
        t.git("config", "remote.team/origin.url", "https://example.invalid/team.git")
        self.assertEqual(shown(team__origin__main=new, origin__main=new), ["origin/main", "team/origin/main"])
        self.assertEqual(shown(team__origin__main=old), [])
        t.git("config", "--remove-section", "remote.team/origin")
        self.assertIn("git remote set-head origin --auto", lanes.unknown_main(t.root, {}))
        # A second remote without a main branch is named. Fetching origin again would change nothing.
        t.git("config", "remote.deploy.url", "https://example.invalid/deploy.git")
        self.assertEqual(shown(origin__main=new), [])
        for policy, branch in (({}, "main or master"), ({"delivery": "main"}, "main")):
            told = lanes.unknown_main(t.root, policy)
            self.assertIn("remote deploy has no fetched branch %s. Run git fetch deploy." % branch, told)
            self.assertNotIn("fetch origin", told)
        t.git("config", "--remove-section", "remote.deploy")
        # A known project that was never fetched leaves nothing that could prove it.
        t.git("config", "remote.upstream.url", "https://example.invalid/upstream.git")
        self.assertEqual(shown(origin__main=new), [])
        self.assertEqual(shown(origin__main=new, upstream__trunk=old), [])
        self.assertIn("git fetch upstream", lanes.unknown_main(t.root, {}))
        self.assertIn("branch release of upstream is known here. Run git fetch upstream",
                      lanes.unknown_main(t.root, {"delivery": "release"}))
        # The own fork is ahead, and the project is not.
        for policy in ({}, {"delivery": "main"}):
            self.assertEqual(shown(policy, origin__main=new, upstream__main=old), [])
            self.assertEqual(shown(policy, origin__main=old, upstream__main=new), ["upstream/main"])
        t.git("config", "--remove-section", "remote.upstream")
        # An unusual default branch counts, but not the open branch of another working folder.
        feature = dict(origin__feature=new, origin__main=old, origin__HEAD="origin/feature")
        self.assertEqual(shown(**feature), ["origin/feature"])
        for url in (t.root, t.root / ".git"):
            t.git("config", "remote.origin.url", str(url))
            self.assertEqual(shown(**feature), [])
        bare = t.root.parent / "bare.git"
        _fixture_git(t.root, "init", "-q", "--bare", str(bare))
        t.git("config", "remote.origin.url", str(bare))
        self.assertEqual(shown(**feature), ["origin/feature"])
        t.git("config", "remote.origin.url", str(t.root))
        self.assertEqual(shown(origin__feature=new, origin__HEAD="origin/feature"), [])

    def test_a_check_that_writes_into_the_project_is_told_which_file(self):
        t = self.t
        cfg = ws.config(t.root)
        cfg["lite"]["checks"]["build"] = ["{python}", "-I", "-c", "open('report.txt', 'w').write('private')"]
        ws.save(t.root, ws.CONFIG, cfg)
        t.rebase()
        t.ui.write_bytes(b"changed")
        item = t.cli("lite")
        for path in t.root.rglob("*"):
            if path.is_file() and ".git" not in path.parts:
                os.utime(path, (10**9, 10**9))
        text = t.run_local(item, 2)
        self.assertIn("Written meanwhile: report.txt. Preview lite again", text)
        self.assertNotIn("private", text)

    def test_a_failed_check_says_how_to_see_the_reason(self):
        t = self.t
        cfg = ws.config(t.root)
        code = "import sys; print('private line', flush=True); print('\\x1b[31mred\\x1b[0m', file=sys.stderr); sys.exit(3)"
        cfg["lite"]["checks"]["build"] = ["{python}", "-I", "-c", code]
        ws.save(t.root, ws.CONFIG, cfg)
        t.rebase()
        t.ui.write_bytes(b"changed")
        item = t.cli("lite")

        def run(*more):
            err = io.StringIO()
            with (patch.object(sys, "argv", ["loomix", "--root", str(t.root), "--session", "author", "lite", "--run",
                                             "--trust", item["diff"], *more]),
                  contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(err)):
                self.assertEqual(test_lite.loom.main(), 1)
            return test_lite.json.loads(out.getvalue()), err.getvalue()

        result, shown = run()
        self.assertIn("Check failed: build. It ended with exit code 3", result["next"])
        self.assertIn("--show-output", result["next"])
        self.assertNotIn("private line", str(result) + shown)
        result, shown = run("--show-output")
        self.assertIn("private line\nred", shown)
        self.assertNotIn("\x1b", shown)
        self.assertNotIn("private line", str(result) + (t.root / lite.LAST).read_text("utf8"))
        t.cli("lite", "--show-output", code=2)

    def test_preview_servers_of_claude_do_not_count_as_input(self):
        t = self.t
        (t.root / ".git/info/exclude").write_text(".claude/\n", "utf8")
        self.put(".claude/launch.json", "{}")
        t.ui.write_bytes(b"changed")
        self.expect("lite")
        self.put(".claude/hooks/run.sh", "x")
        self.expect("full", ".claude/hooks")


if __name__ == "__main__":
    unittest.main()
