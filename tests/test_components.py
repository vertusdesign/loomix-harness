"""Real CLI and graph controls for projects without a hand-written map."""
import json
from contextlib import ExitStack
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))


class Components(TestCase):
    def setUp(self):
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.root = Path(self.stack.enter_context(TemporaryDirectory())).resolve()

    def put(self, name, content):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content.encode())

    def cli(self, *args):
        proc = subprocess.run([sys.executable, "-I", "-B", "-X", "utf8", SCRIPTS / "loomix.py",
                               "--root", self.root, *args], capture_output=True)
        self.assertEqual(proc.returncode, 0, proc.stderr.decode("utf8", "replace")[:300])
        return json.loads(proc.stdout)

    def pair(self):
        self.put("lib.py", "number = 7\n")
        for name in ("left", "right"):
            self.put(name + ".py", "from lib import number\n")
            self.put("tests/test_" + name + ".py",
                     f"import unittest, {name}\nclass Case(unittest.TestCase):\n"
                     f" def test_number(self): self.assertEqual({name}.number, 7)\n")

    def test_empty_then_first_sources_and_real_focused_run(self):
        initial = self.cli("init", "--goal", "Portable pair")
        self.assertFalse(initial["components"]["checks"])
        self.pair()
        self.cli("adapt", "--apply")
        cfg = (self.root / ".loom/project.json").read_bytes()
        current = self.cli("plan")
        self.assertEqual(len(current["checks"]), 2)
        self.assertFalse(current["missing"])
        self.cli("preflight", "--snapshot", "--trust", current["candidate"])
        self.put("left.py", "from lib import number\nlabel = 'local'\n")
        selection = self.cli("preflight")
        self.assertEqual(len(selection["selected"]), 1, selection)
        self.cli("preflight", "--focused", "--trust", selection["candidate"])
        self.put("lib.py", "number = 7\n# shared\n")
        self.assertEqual(len(self.cli("preflight")["selected"]), 2)
        self.assertEqual(cfg, (self.root / ".loom/project.json").read_bytes())

    def test_new_edge_and_deletion(self):
        self.pair()
        def seen():
            return self.cli("components", "--changed", "left.py")
        self.assertEqual(seen()["affected_tests"], ["tests/test_left.py"])
        self.put("right.py", "import left as common\nnumber = common.number\n")
        self.assertEqual(len(seen()["affected_tests"]), 2)
        self.put("right.py", "number = 7\n")
        self.assertEqual(len(seen()["affected_tests"]), 1)
        (self.root / "left.py").rename(self.root / "moved.py")
        self.assertTrue(seen()["question"]["recommendation"])


    def test_polyglot_and_wrappers(self):
        self.put("web/site.html", '<script src="./index.js"></script>')
        self.put("web/index.js", "export {other} from '../shared/helpers.js';")
        self.put("shared/helpers.js", "export const other = 1;")
        self.put("tests/ui.test.mjs", "import test from 'node:test'; import '../web/index.js';")
        self.put("server/feature.php", "<?php require_once __DIR__ . '/part.php';")
        self.put("server/part.php", "<?php function score() {}")
        self.put("tests/test.php", "<?php require '../server/feature.php';")
        self.put("tools/all.py", "import subprocess\nsubprocess.run(['node','tests/ui.test.mjs'])")
        data = self.cli("components", "--changed", "shared/helpers.js")
        self.assertEqual(data["affected_tests"], ["tests/ui.test.mjs"])
        self.assertIn("web/site.html", data["routes"])
        self.assertIn("tools/all.py", data["graph"]["wrappers"])
        self.assertTrue(data["question"]["options"])
        data = self.cli("components", "--changed", "server/part.php")
        self.assertEqual(data["affected_tests"], ["tests/test.php"])
        self.assertFalse(data["admission"])

    def test_manual_configuration_and_unknown_inputs(self):
        self.pair()
        self.cli("init", "--goal", "Manual")
        self.put("reader.py", "import importlib\nimportlib.import_module(input())")
        cfg = self.root / ".loom/project.json"
        raw = json.loads(cfg.read_bytes())
        raw["checks"] = [dict(id="owner", covers=["regression"], argv=["{python}", "-I", "reader.py"])]
        cfg.write_bytes(json.dumps(raw).encode())
        self.assertEqual(self.cli("plan")["checks"], ["owner"])
        data = self.cli("components", "--changed", "reader.py")
        self.assertTrue(data["question"]["ask"])
        self.assertEqual(raw, json.loads(cfg.read_bytes()))

    def test_hidden_readers_and_individual_questions(self):
        import component_map
        files = {"lib.mjs": "export const x = 1", "unit.test.mjs": "import{x}from'./lib.mjs';",
                 "tools/run.py": "from subprocess import run as go\ngo(['python','core.py'])",
                 "core.py": "value = 7", "other.py": "label = 'core.py'",
                 "package.json": '{"scripts":{"test":"node --test && node extra.js"}}'}
        files["tests/guard_test.py"] = "def test_guard(): assert True"
        files["worker.js"] = "import {execFileSync as go} from 'node:child_process'; go('node',['lib.mjs'])"
        graph = component_map.analyze(files, lambda n: files[n].encode())
        self.assertIn("tests/guard_test.py", graph["tests"])
        self.assertIn("worker.js", graph["wrappers"])
        self.assertIn("lib.mjs", graph["edges"]["worker.js"])
        self.assertIn("lib.mjs", graph["edges"]["unit.test.mjs"])
        self.assertEqual(graph["edges"]["tools/run.py"], {"core.py": "command"})
        self.assertNotIn("other.py", graph["edges"])
        self.assertIn("package.json", graph["issues"])
        routes = component_map.observed({"app": {"bridge": 1}, "bridge": {"core": 1},
                                         "other": {"test_link.py": 1}, "test_link.py": {"core": 1}},
                                        ["core"], ["app", "other"])
        self.assertEqual(routes, {"core": ["core"], "app": ["core", "bridge", "app"]})
        self.pair()
        self.put("other.py", files["other.py"])
        info = self.cli("components", "--changed", "other.py", "--changed", "left.py")
        self.assertIn("other.py", str(info["question"]))
        self.put("package.json", files["package.json"])
        self.cli("init")
        self.assertTrue(self.cli("plan")["missing"])

    def test_script_resources_stay_with_the_entry_point(self):
        import component_map
        files = {"catalog.csv": "", "store.py": "if __name__ == '__main__':\n open('catalog.csv')",
                 "api.py": "import store", "tests/test_api.py": "import api",
                 "tests/test_cli.py": "import subprocess\nsubprocess.run(['python','store.py'])"}
        def readers():
            data = component_map.analyze(files, lambda n: files[n].encode())
            return set(component_map.walk(data["edges"], ["catalog.csv"])) & set(data["tests"])
        files["tests/test_run.py"] = "import runpy; runpy.run_path('store.py')"
        self.assertEqual(readers(), {"tests/test_cli.py"})
        files["tests/test_run.py"] = "import runpy; runpy.run_path('store.py', run_name='__main__')"
        self.assertEqual(readers(), {"tests/test_cli.py", "tests/test_run.py"})
        del files["tests/test_run.py"]
        files["store.py"] += "\nelse:\n open('catalog.csv')"
        self.assertEqual(readers(), {"tests/test_cli.py", "tests/test_api.py"})

    def test_idle_route_scans_once(self):
        import workspace as ws
        import test_flow
        from unittest.mock import patch
        self.pair()
        self.cli("init", "--goal", "Route once")
        with patch.object(ws, "inventory", wraps=ws.inventory) as scan:
            test_flow.Work.cli(self, "route", "change", "--with-plan")
            self.assertEqual(scan.call_count, 1)

    def test_save_keeps_auto_policy_live(self):
        import workspace as ws
        self.pair()
        self.cli("init")
        original = ws.read(self.root, ws.CONFIG)
        view = ws.config(self.root)
        self.assertIn("final_scope", view)
        view["profiles"].append("docs")
        ws.save(self.root, ws.CONFIG, view)
        self.assertEqual(ws.read(self.root, ws.CONFIG), dict(original, profiles=["docs"]))
        self.put("right.py", "from left import number")
        updated = ws.config(self.root)
        self.assertTrue(all("left.py" in a["paths"] for a in updated["preflight"]["areas"]))
        updated["checks"] = [dict(id="custom", covers=["regression"], argv=["{python}", "-V"])]
        ws.save(self.root, ws.CONFIG, updated)
        self.assertEqual(ws.config(self.root)["checks"], updated["checks"])
        self.assertNotIn("preflight", ws.config(self.root))

    def test_real_final_selection(self):
        self.finish_pair(2)

    def test_mixed_stack_final(self):
        import shutil
        if not shutil.which("node") or int(subprocess.check_output(
                ["node", "-p", "process.versions.node.split('.')[0]"])) < 20:
            self.skipTest("Requires Node 20 or later")
        self.put("package.json", '{"type":"module"}')
        self.put("client/thing.js", "export const answer = 7")
        self.put("client/thing.test.mjs", "import test from 'node:test'; import {answer} from './thing.js'; "
                 "test('answer', () => { if (answer != 7) throw Error() })")
        import os
        from unittest.mock import patch
        import check_inputs
        name = "client/empty.test.mjs"
        self.put(name, "import 'node:test'")
        empty = subprocess.run([sys.executable, "-I", "-B", SCRIPTS / "adapter.py", "node-test", name],
                               cwd=self.root, capture_output=True)
        self.assertNotEqual(empty.returncode, 0)
        (self.root / name).unlink()
        cfg = dict(checks=[dict(id="web", argv=["{python}", "-I", "-B", "{loom}/scripts/adapter.py",
                                                "node-test", "client/thing.test.mjs"])], models=[])
        original = check_inputs.measure(self.root, cfg)
        with patch.dict(os.environ, NODE_OPTIONS="--no-warnings"):
            self.assertNotEqual(original, check_inputs.measure(self.root, cfg))
        self.finish_pair(3)

    def finish_pair(self, count):
        import test_flow
        import workspace as ws
        import flow
        import os
        from unittest.mock import patch
        home = Path(self.stack.enter_context(TemporaryDirectory())).resolve()
        self.stack.enter_context(patch.object(Path, "home", return_value=home))
        self.stack.enter_context(patch.dict(os.environ, {}))
        os.environ.pop("LOOMIX_RUNNER_STATE_DIR", None)
        self.pair()
        self.put("request.txt", "Update one calculation")
        self.cli = test_flow.Work.cli.__get__(self)
        self.cli("init", "--goal", "Independent calculations")
        self.qualify = test_flow.Work.qualify.__get__(self)
        self.review = test_flow.Work.review.__get__(self)
        key = next(c["id"] for c in ws.config(self.root)["checks"] if "test_left.py" in c["argv"])
        for task in ("First", "Second"):
            self.cli("start", "--task", task, "--mode", "FAST")
            t = ws.read(self.root, flow.TASK)
            t.update(owner="writer", requirements=[dict(id="R-1", source="request.txt", text="Change left",
                     expect="Return seven", check=key)], decisions={"R-1": "Exercise left"},
                     packages=[dict(worker="alice", paths=["left.py"], components=["left"])])
            first, second, tech = [dict(actor=k, session="s-" + k, provider="one", summary=k + " control")
                                   for k in ("red", "green", "blue")]
            t.update(plans=[first, second], technical=tech)
            ws.save(self.root, flow.TASK, t)
            self.cli("e1")
            self.cli("w1")
            self.put("left.py", "from lib import number\nlabel = '" + task + "'\n")
            result = self.cli("plan")
            if task == "First":
                self.assertEqual(len(result["checks"]), count)
                test_flow.Work.finish(self)
                self.cli("archive", "--task", task, "--reason", "Verified")
            else:
                self.assertEqual(result["components"]["affected_tests"], ["tests/test_left.py"])
                self.assertEqual(result["checks"], [key], result.get("final_scope"))
                test_flow.Work.finish(self)
