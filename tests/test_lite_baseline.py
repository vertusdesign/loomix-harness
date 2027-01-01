"""What becomes the next baseline, which results survive a branch switch, and whether a refusal names its cause."""

from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_lite_daily
import edits
import flow
import gate
import lite
import workspace as ws

UI = test_lite_daily.UI
FINDING = "Read every line and tried an empty list"


class Baseline(test_lite_daily.Daily):
    # Reuse the fixture without repeating the inherited tests.
    for _name in [n for n in vars(test_lite_daily.Daily) if n.startswith("test_")]:
        locals()[_name] = None
    del _name

    def commit(self, text="Change"):
        self.t.git("add", ".")
        self.t.git("commit", "-qm", text)
        return self.t.git("rev-parse", "HEAD")

    def approve(self, code=0):
        run = self.t.run_local(self.t.cli("lite"), 1)["run"]
        return self.t.cli("--session", "reader", "lite", "--approve", run, "--trust", self.t.cli("lite")["diff"],
                          "--finding", FINDING, code=code)

    def test_a_reviewed_result_becomes_the_baseline_without_a_remote(self):
        t = self.t
        self.put("app/src/v3/res/raw/watchface.xml", "<WatchFace width='1'/>")
        self.expect("standard")
        t.run_local(t.cli("lite"), 1)
        head = self.commit()
        self.assertIn("No complete evidence", t.cli("lite", "--advance", code=2))
        self.approve()
        self.put(UI + "Title.swift", "later")
        self.assertIn("Commit or restore", t.cli("lite", "--advance", code=2))
        t.git("checkout", "-q", "--", ".")
        self.assertEqual(t.cli("lite", "--advance")["base"], head)
        self.assertEqual(self.look()[0], "clean")
        # The next small edit is small again.
        self.put(UI + "Title.swift", "later")
        self.expect("lite")
        # A passed LITE result stays part of the sum that the size limits count.
        t.run_local(t.cli("lite"))
        self.commit()
        self.assertEqual(t.cli("lite", "--gate")["status"], "passed")
        t.cli("lite", "--advance", code=2)

    def test_a_full_change_needs_a_reviewer_to_become_the_baseline(self):
        t = self.t
        self.put(UI + "Title.swift", "FileManager.default.removeItem(at: url)")
        head = self.commit()
        self.expect("full", "sensitive operation")
        with patch.object(gate, "evidence", return_value=dict(status="verified", review=None)):
            message = t.cli("lite", "--advance", code=2)
            self.assertIn("Another person has to review", message)
            self.assertIn("Title.swift", message)
        with patch.object(gate, "evidence", return_value=dict(status="verified", review=dict(reviewer="reader"))):
            self.assertEqual(t.cli("lite", "--advance")["base"], head)
        # A seal alone is enough for an edit that LITE would accept without a second person.
        self.put("Resources/l10n/lang1/Label.strings", '"label"="go";')
        self.commit()
        with patch.object(gate, "evidence", return_value=dict(status="verified", review=None)):
            t.cli("lite", "--advance")

    def test_changed_settings_do_not_hide_pending_files(self):
        t = self.t
        self.put(UI + "Title.swift", "FileManager.default.removeItem(at: url)")
        head = self.commit()
        self.assertIn("Keep the existing baseline", t.cli("lite", "--anchor", head, code=2))
        cfg = ws.config(t.root)
        cfg["lite"]["timeout_seconds"] = 301
        ws.save(t.root, ws.CONFIG, cfg)
        found = t.cli("lite", "--anchor", self.commit())
        self.assertEqual((found["unreviewed"], found["unreviewed_count"]), ([UI + "Title.swift"], 1))
        # Nothing but the settings changed.
        cfg["lite"]["timeout_seconds"] = 302
        ws.save(t.root, ws.CONFIG, cfg)
        self.assertNotIn("unreviewed", t.cli("lite", "--anchor", self.commit()))
        # A program below .loom can belong to the checks themselves.
        self.put(".loom/checks/unit.py", "pass")
        cfg["lite"]["timeout_seconds"] = 303
        ws.save(t.root, ws.CONFIG, cfg)
        self.assertEqual(t.cli("lite", "--anchor", self.commit())["unreviewed"], [".loom/checks/unit.py"])

    def test_every_open_branch_keeps_its_result(self):
        t = self.t
        t.git("checkout", "-qb", "one")
        self.put("app/src/v3/res/raw/watchface.xml", "<WatchFace width='1'/>")
        self.approve()
        self.commit()
        t.git("checkout", "-qb", "two", t.base)
        self.put(UI + "Title.swift", "two")
        t.run_local(t.cli("lite"))
        self.commit()
        t.git("checkout", "-q", "one")
        self.assertEqual(t.cli("lite", "--gate")["status"], "passed")
        # A new run of the same edit replaces its result, also a better one.
        with patch.object(lite, "_check", side_effect=ValueError("no")):
            t.run_local(t.cli("lite"), 1)
        self.assertEqual(t.cli("lite", "--gate", code=1)["status"], "missing")
        t.git("checkout", "-q", "two")
        self.assertEqual(t.cli("lite", "--gate")["status"], "passed")
        rows = lite._load(t.root, lite.LAST)["earlier"]
        self.assertFalse([row for row in rows if "earlier" in row])
        for number in range(lite.RESULTS + 2):
            self.put(UI + "Title.swift", "edit %d" % number)
            t.run_local(t.cli("lite"))
        self.assertEqual(len(lite._load(t.root, lite.LAST)["earlier"]), lite.RESULTS)

    def test_a_history_problem_names_the_way_out(self):
        t = self.t
        t.git("checkout", "-qb", "feature")
        self.put(UI + "Title.swift", "feature")
        self.commit()
        t.git("checkout", "-qb", "moved", t.base)
        self.put("Resources/l10n/lang1/Label.strings", '"label"="main";')
        t.rebase()
        t.git("checkout", "-q", "feature")
        self.expect("full", "This branch does not contain the baseline. Rebase it")
        t.git("merge", "-q", "-m", "Both", "moved")
        self.expect("full", "A merge combined two different sides")
        t.git("reset", "-q", "--hard", "HEAD^1")
        t.git("rebase", "-q", "moved")
        self.expect("lite")
        # A merge that adds nothing is not the reason.
        t.git("checkout", "-q", "moved")
        t.git("merge", "-q", "--no-ff", "-m", "Merge", "feature")
        self.expect("lite")
        for mode in ("+x", "-x"):
            t.git("update-index", "--chmod=" + mode, UI + "Title.swift")
            t.git("commit", "-qm", "Mode")
        t.git("checkout", "-q", "--", ".")
        self.expect("full", "mode change or complex history")

    def test_another_terminal_is_named(self):
        t = self.t
        self.put(UI + "Title.swift", "label")
        t.run_local(t.cli("lite"))
        self.assertEqual(t.cli("lite", "--gate")["status"], "passed")
        with patch.dict(lite.os.environ, TZ="Asia/Tokyo"):
            found = t.cli("lite", "--gate", code=1)
        self.assertEqual(found["status"], "missing")
        self.assertIn("This terminal differs from the one of the last check: TZ", found["next"])

    def test_work_from_before_an_accepted_task_stays_visible(self):
        t = self.t
        self.put(UI + "Other.swift", "FileManager.default.removeItem(at: url)")
        start = self.commit()
        self.put(UI + "Title.swift", "label")
        self.commit()
        record = dict(start=start, before_start=["notes.txt", ws.CONFIG])
        ws.save(t.root, flow.ACCEPTED, dict(record=record, checksum=ws.digest(record)))
        with patch.object(flow, "accepted", return_value=True):
            found = t.cli("lite", "--advance")
        self.assertEqual(found["unreviewed"], ["Sources/App/UI/Other.swift", "notes.txt"])

    def test_an_open_conflict_is_named(self):
        t = self.t
        t.git("checkout", "-qb", "feature")
        self.put(UI + "Title.swift", "feature")
        self.commit()
        t.git("checkout", "-qb", "other", t.base)
        self.put(UI + "Title.swift", "other")
        self.commit()
        with self.assertRaises(Exception):
            t.git("merge", "-q", "feature")
        self.assertIn("conflict in " + UI + "Title.swift", t.cli("lite", code=2))
        # Whoever resolves it still gets the guides.
        found = t.cli("route", "change", "--with-plan", "--read")
        self.assertEqual(found["mode"], "FULL")
        self.assertIn("conflict in " + UI + "Title.swift", str(found["local"]))

    def test_a_file_name_elsewhere_does_not_switch_lite_off(self):
        t = self.t
        self.put("Sources/App/Data/worker.py", "X = 1")
        self.put("Sources/App/Data/sizes.csv", "a,b")
        t.git("add", ".")
        t.cli("adapt", "--apply")
        self.assertNotIn("limit", t.cli("lite", "--anchor", self.commit()))
        self.put(UI + "Title.swift", "label")
        self.expect("lite")
        self.put("Sources/App/Data/sizes.csv", "a,b,c")
        self.expect("full", "data (Sources/App/Data/sizes.csv)")
        t.git("checkout", "-q", "--", ".")
        cfg = ws.config(t.root)
        cfg["profiles"].append("data")
        ws.save(t.root, ws.CONFIG, cfg)
        t.cli("adapt", "--apply")
        self.assertIn("data (profiles in .loom/project.json)", t.cli("lite", "--anchor", self.commit())["limit"])
        self.put(UI + "Title.swift", "label")
        self.expect("full", "data (profiles in .loom/project.json)")

    def test_a_backend_file_still_needs_the_managed_cycle(self):
        t = self.t
        self.put("Sources/App/Data/schema.sql", "select 1")
        t.git("add", ".")
        t.cli("adapt", "--apply")
        self.assertIn("persistence (Sources/App/Data/schema.sql)", t.cli("lite", "--anchor", self.commit())["limit"])

    def test_more_calls_with_effects_are_noticed(self):
        for line in ("try await product.purchase()", "SKPaymentQueue.default().add(payment)", "new PaymentRequest(a, b)",
                     "stripe.confirmCardPayment(secret)", "manager.requestAlwaysAuthorization()",
                     "center.requestAuthorization(options: [.alert])", "navigator.mediaDevices.getUserMedia(all)",
                     "navigator.geolocation.getCurrentPosition(show)", "let key = \"sk_live_" + "a1" * 8 + "\"",
                     "let token = \"ghp_" + "a1" * 12 + "\"", "indexedDB.deleteDatabase(name)",
                     "SMLoginItemSetEnabled(id, true)", "dlopen(path, RTLD_NOW)", "Geolocation.watchPosition(show)", "let geo = navigator.geolocation",
                     "let request = PKPaymentRequest()", "let key = \"sk-ant-" + "a1-" * 8 + "\"",
                     "let token = \"github_pat_" + "a1" * 12 + "\"", "let id = \"ASIA" + "A1" * 8 + "\""):
            with self.subTest(line=line):
                self.put(UI + "Title.swift", line)
                self.expect("full", "sensitive operation")
        for line in ("new WebSocket(address)", "let request = new XMLHttpRequest()", "urllib.request.urlopen(address)",
                     "navigator.sendBeacon(address)", "localStorage.clear()", "defaults.removeObject(forKey: key)",
                     "eval(text)", "getpass.getpass()"):
            with self.subTest(line=line):
                self.put(UI + "Title.swift", line)
                self.expect("standard", "review signal")
        for line in ('Text("Purchase the full version")', "Label(\"Authorization\", systemImage: \"key\")", "let purchased = true",
                     "// The socket stays closed", "retrieval(text)", "let skLive = theme.gh_color",
                     # Players, labels and lists use the same words.
                     "@State private var watchPosition: CGPoint = .zero", "let stopwatchPosition = CGPoint(x: 10, y: 20)",
                     "seekBar.progress = player.getCurrentPosition()", "Text(stringResource(R.string.confirm_payment))",
                     "case .confirmPayment: Image(name)", "model.showPaymentRequest = true", "view.taskPaymentLabel.hidden = true",
                     "PKPaymentButton(type, style)", "getUserMediaItems(user)", "let source = event.eventSource",
                     "let asiaPacificEndpoints = [name]", "case asiaMarketIndicators",
                     "// Add a new function (see the guide)", "from urllib.parse import quote", "width = socket.width"):
            with self.subTest(line=line):
                self.put(UI + "Title.swift", line)
                self.expect("lite")

    def test_a_small_edit_of_three_folders_and_translations_stay_local(self):
        self.start("web/**", **{"web/index.html": "<p>", "web/js/app.js": "a()", "web/css/main.css": "p {}",
                                "web/i18n/en.json": '{"ok": "OK"}', "web/data.json": "{}"})
        for name in ("web/index.html", "web/js/app.js", "web/css/main.css"):
            self.put(name, "b")
        self.expect("lite")
        self.put("web/js/app.js", "\n".join("b%d()" % n for n in range(50)))
        self.expect("standard", "wide change")
        self.t.git("checkout", "-q", "--", ".")
        for name in ("en.json", "pt-BR.json", "messages.de.json", "uk/common.json"):
            self.put("web/i18n/" + name, '{"ok": "Done"}')
            self.expect("lite")
        # Such a folder can also be a package with settings of its own.
        for name in ("project.json", "tsconfig.json", "app.json"):
            self.put("web/i18n/" + name, '{"strict": false}')
            self.expect("standard", "review signal: web/i18n/" + name)
            (self.t.root / "web/i18n" / name).unlink()
        self.put("web/data.json", "[]")
        self.expect("standard", "review signal")

    def test_a_path_refusal_names_its_own_cause(self):
        self.start("more/**", **{"more/TitleTests.swift": "a"})
        self.put(".gitignore", "x")
        self.expect("full", "protected path: .gitignore")
        (self.t.root / ".gitignore").unlink()
        (self.t.root / "more/TitleTests.swift").unlink()
        self.expect("full", "deleted test: more/TitleTests.swift")

    def test_a_test_follows_a_renamed_module(self):
        code = "def shorten(text):\n    return text[:3]\n"
        body = "import unittest\nfrom notes.text import shorten\n\n\nclass A(unittest.TestCase):\n    def test_a(self):\n" \
               "        self.assertEqual(shorten('abcd'), 'abc')\n"
        self.start("notes/**", "tests/**", **{"notes/text.py": code, "notes/other.py": "def shorten(text): pass\n",
                                                "tests/test_text.py": body})
        t = self.t
        t.git("mv", "notes/text.py", "notes/shorten.py")
        self.put("tests/test_text.py", body.replace("notes.text", "notes.shorten"))
        self.expect("standard", "import of a renamed file: tests/test_text.py")
        # Another module, a changed assertion or a renamed file with new content could hide a weaker test.
        for text in (body.replace("notes.text", "notes.other"),
                     body.replace("notes.text", "notes.shorten").replace("'abc'", "'abcd'")):
            self.put("tests/test_text.py", text)
            self.expect("full", "changed existing test code")
        self.put("tests/test_text.py", body.replace("notes.text", "notes.shorten"))
        self.put("notes/shorten.py", code.replace("3", "4"))
        self.expect("full", "only while its content stays the same")

    def test_a_renamed_module_has_to_be_the_one_that_loads(self):
        good, test = "def total(a): return sum(a)\n", "import unittest\nfrom %s import total\n\n\nclass A(unittest.TestCase):\n" \
            "    def test_a(self):\n        self.assertEqual(total([1]), 1)\n"
        script = "import { total } from '%s'\ntest('a', () => { expect(total([1])).toBe(1) })\n"
        for label, old, new, before, after, name, was, now in (
                ("another file with that name", "legacy/calc.py", "legacy/calc_sum.py", {"calc.py": good},
                 {"calc.py": "def total(a): return 0\n", "calc_sum.py": good}, "tests/test_calc.py", test % "calc", test % "calc_sum"),
                ("a package that loads first", "notes/text.py", "notes/words.py", {}, {"notes/words/__init__.py": good},
                 "tests/test_calc.py", test % "notes.text", test % "notes.words"),
                ("a folder with an index", "src/calc.ts", "src/sum.ts", {}, {"src/sum/index.ts": "x"},
                 "tests/calc.test.ts", script % "../src/calc", script % "../src/sum"),
                ("another platform", "src/calc.ts", "src/sum.ts", {}, {"src/sum.ios.ts": "x"},
                 "tests/calc.test.ts", script % "../src/calc", script % "../src/sum"),
                ("other neighbors", "src/calc.ts", "src/mock/calc.ts", {}, {"src/mock/impl.ts": "x"},
                 "tests/calc.test.ts", script % "../src/calc", script % "../src/mock/calc")):
            with self.subTest(label):
                text = "export * from './impl'\n" if old.endswith(".ts") else "def total(a): return sum(list(a))\n"
                self.start("src/**", "notes/**", "legacy/**", "tests/**", "calc*.py", **{old: text, name: was, **before})
                (self.t.root / new).parent.mkdir(parents=True, exist_ok=True)
                self.t.git("mv", old, new)
                self.put(name, now)
                if not before and label != "other neighbors":
                    self.expect("standard", "import of a renamed file")
                for path, data in after.items():
                    self.put(path, data)
                self.expect("full", "changed existing test code")
                self.t.git("add", "-A")
                self.t.git("reset", "-q", "--hard", "HEAD")

    def test_paths_of_moved_files(self):
        for name, old, new, prior, current in (
                ("tests/a.test.js", "src/total.js", "src/sum.js", "import { a } from '../src/total.js'", "import { a } from '../src/sum.js'"),
                ("tests/a.test.ts", "src/total.ts", "lib/sum.ts", 'const a = require("../src/total")', 'const a = require("../lib/sum")'),
                ("src/a.test.js", "src/total.js", "src/sum.js", "import a from './total'", "import a from './sum'"),
                ("tests/test_a.py", "src/notes/text.py", "src/notes/short.py", "import notes.text as t", "import notes.short as t"),
                # Other files and plain words stay.
                ("tests/a.test.js", "src/total.js", "src/sum.js", "import a from '../lib/total.js' // total", None),
                ("tests/test_a.py", "notes/text.py", "notes/short.py", "import notes.texts\nx = 'notes.text'", None)):
            with self.subTest(prior=prior):
                self.assertEqual(edits.follow(prior, name, [(old, new)]), current or prior)

    def test_the_route_says_why_an_edit_is_not_local(self):
        t = self.t
        self.put(UI + "Title.swift", "label")
        for guide in ("write", "concise", "performance", "preflight"):
            self.assertEqual(t.cli("route", "change", guide)["mode"], "LITE", guide)
        found = t.cli("route", "change", "security")
        self.assertEqual((found["mode"], found["local_skipped"]), ("FULL", "Local checks cannot accompany: security"))
        self.put(UI + "Title.swift", "FileManager.default.removeItem(at: url)")
        found = t.cli("route", "change", "write", "--scope", "mechanical")
        self.assertEqual(found["mode"], "FULL")
        self.assertIn("sensitive operation", found["scope_ignored"])
        self.assertIn("No active task", t.cli("route", "resume", code=2))
        self.assertIn("one context manifest", t.cli("route", "change", "--reuse", "new", code=2))


if __name__ == "__main__":
    unittest.main()
