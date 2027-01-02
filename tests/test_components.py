"""Real CLI and graph controls for projects without a hand-written map."""
import json
from contextlib import ExitStack
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase, mock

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
                 "core.py": "value = 7", "other.py": "'core.py'\nlabel = 'see core.py'",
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
        import flow
        import workspace as ws
        # A third task with a requirement on the whole suite. A recipient gets its parts as one result.
        old = ws.read(self.root, flow.TASK)
        self.cli("archive", "--task", "Second", "--reason", "Verified")
        self.cli("start", "--task", "Third", "--mode", "FAST")
        t = ws.read(self.root, flow.TASK)
        t.update({k: old[k] for k in ("owner", "requirements", "decisions", "packages", "plans", "technical")})
        t["requirements"][0]["check"] = "unit"
        ws.save(self.root, flow.TASK, t)
        self.cli("e1")
        self.cli("w1")
        self.put("left.py", "from lib import number\nlabel = 'Third'\n")
        plan = self.cli("plan")
        self.assertEqual((len(plan["checks"]), plan["final_scope"]["reason"]), (2, "all-affected"))
        self.assertEqual(set(self.cli("preflight")["selected"]), set(plan["checks"]))
        import test_flow
        test_flow.Work.finish(self)
        body = ws.read(self.root, self.cli("handoff")["path"])["body"]
        self.assertEqual(body["checks"]["unit"], dict(passed=2, failed=0, skipped=0))
        t["requirements"][0]["check"] = "gone"
        ws.save(self.root, flow.TASK, t)
        self.assertIn("unit means all of them", self.cli("plan", fail=True))

    def test_a_consumer_that_only_names_the_module_runs_again(self):
        self.put("tests/test_named.py", "from unittest import TestCase, mock\nclass Case(TestCase):\n"
                 " def test_label(self):\n  with mock.patch('left.label', 1, create=True): pass\n")
        self.finish_pair(3, "test_named.py")

    def test_hidden_consumers_reach_the_graph(self):
        import component_map
        import warnings
        files = {"lib/more/__init__.py": "__all__ = []\n__all__.append('two')", "lib/more/two.py": "", "tests/unit/core.py": "",
                 "data/log.ini": "class=lib.core.Short",
                 "plugins/__init__.py": "__all__ = [f[:-3] for f in glob.glob(dirname(__file__) + '/*.py')]",
                 "lib/core.py": "v = 1", "lib/names.py": "", "lib/pkg/__init__.py": "__all__ = ['one']", "lib/pkg/one.py": "",
                 "data/a.npy": "", "data/b.ini": "", "data/core.json": "", "tests/helpers.py": "k = 1", "tests/unit/names.py": "",
                 "app/settings.py": "DATABASE = 'data/b.ini'", "bin/tool": "#!/usr/bin/env python3\nimport core",
                 "pages/list.html": "{% extends 'base.html' %}", "pages/base.html": "",
                 "client.py": "'data/a.npy'\nclient.patch('/lib/core')\ncfg.get('data')\nlog('tests')\n"
                              "get(f'https://host/{1}')\nget('https://host/data/a.npy')\nx['lib'] = y == 'data'"}
        # Each text names the way a test can reach the second value.
        wanted = dict(
            path=("import sys\nsys.path.insert(0, 'lib')\nimport core", "lib/core.py"),
            both=("import sys\nsys.path.insert(0, 'lib')\nimport names", "lib/names.py"),
            package=("from pkg import anything", "lib/pkg/__init__.py"),
            star=("from pkg import *", "lib/pkg/one.py"),
            grown=("from more import *", "lib/more/two.py"),
            logging=("fileConfig('data/log.ini')", "lib/core.py"),
            variable=("import os\nos.environ['SETTINGS'] = 'core'\n", "tests/unit/core.py"),
            binary=("read(b'data/a.npy')", "data/a.npy"),
            several=("c.read('b.ini none.ini'.split())", "data/b.ini"),
            capital=("read('DATA/B.ini')", "data/b.ini"),
            runner=("from helpers import k", "tests/helpers.py"),
            patched=("from unittest.mock import patch\npatch('lib.core.v', 2)", "lib/core.py"),
            table=("patch.dict('lib.core.v', x=1)", "lib/core.py"),
            config=("dictConfig({'a': {'()': 'lib.core.Short'}})", "lib/core.py"),
            entry=("resolve_name('lib.core:v')", "lib/core.py"),
            program=("SourceFileLoader('tool', 'bin/tool')", "lib/core.py"),
            literal=("import numpy\nnumpy.load('data/a.npy')", "data/a.npy"),
            keyword=("read(source='data/a.npy')", "data/a.npy"),
            listed=("c.read(['data/b.ini', 'other.ini'])", "data/b.ini"),
            named=("NAME = 'data/b.ini'\nc.read(NAME)", "data/b.ini"),
            default=("def f(name='data/b.ini'): pass", "data/b.ini"),
            imported=("from app import settings\nconnect(settings.DATABASE)", "data/b.ini"),
            joined=("import os\nread(os.path.join('data', 'a.npy'))", "data/a.npy"),
            divided=("from pathlib import Path\nread(Path.cwd() / 'data' / 'b.ini')", "data/b.ini"),
            added=("read('data/' + name + '.ini')", "data/b.ini"),
            percent=("read('data/%s.ini' % name)", "data/b.ini"),
            braces=("read('data/{}.ini'.format(name))", "data/b.ini"),
            formatted=("read(f'data/{name}.npy')", "data/a.npy"),
            tail=("read(f'{base}/b.ini')", "data/b.ini"),
            resource=("get_data('data', 'core.json')", "data/core.json"),
            folder=("import shutil\nshutil.copytree('data', 'out')", "data/a.npy"),
            served=("partial(Handler, directory='data')", "data/a.npy"),
            template=("Environment(loader=FileSystemLoader('pages'))", "pages/base.html"),
            page=("render_template('list.html')", "pages/base.html"))
        gaps = dict(
            here=("import numpy\nfrom pathlib import Path\nHERE = Path(__file__).parent\nx = numpy.load(HERE / name)",
                  "computed file name"),
            direct=("import numpy\nx = numpy.load(__file__ + '.npy')", "computed file name"),
            ending=("c.read(f'{env}.ini')", "computed file name"),
            other=("c.read(ROOT / (env + '.ini'))", "computed file name"),
            suffix=("c.read(Path('b').with_suffix('.ini'))", "computed file name"),
            parent=("c.read('../' + env + '.ini')", "computed file name"),
            everything=("import os\nos.scandir('.')", "dynamic input"),
            module=("import app, os\nx = load(os.path.join(os.path.dirname(app.__file__), name))", "computed file name"),
            alias=("from importlib import import_module as load\nload(name)", "dynamic input"),
            shell=("import os\nos.popen('python3 -m lib.core')", "inspect nested command"),
            asynchronous=("import asyncio\nasyncio.create_subprocess_exec('bin/tool')", "inspect nested command"))
        plain = dict(
            imports="import os, sys\nfrom pathlib import Path\nROOT = Path(__file__).resolve().parents[1]\n"
                    "if str(ROOT) not in sys.path:\n    sys.path.insert(0, str(ROOT))\n"
                    "sys.path[:0] = [os.path.dirname(__file__)]",
            escape="import re\nre.compile('\\d')")
        for name, text in {**{k: v[0] for k, v in {**wanted, **gaps}.items()}, **plain}.items():
            files["tests/unit/test_" + name + ".py"] = text
        web = {"web/price.test.mjs": ("import {p} from './price.mts'", "web/rate.mts"),
               "web/work.test.mjs": ("new Worker('./job.js')", "web/job.js"),
               "web/conf.test.js": ("require('./app.config')", "web/app.config.json"),
               "web/mock.test.mjs": ("mock.module('./job.js')", "web/job.js"),
               "web/find.test.js": ("require.resolve('./job')", "web/job.js"),
               "web/text.test.js": ("load(`data/${name}.json`)", "data/core.json")}
        files.update({"web/rate.mts": "export const r = 1", "web/price.mts": "import {r} from './rate.mts'", "web/job.js": "",
                      "web/app.config.json": "{}", **{name: text for name, (text, _) in web.items()}})
        files["web/meta.test.mjs"] = "import test from 'node:test'; read(new URL('./app.config.json', import.meta.url))"
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            graph = component_map.analyze(files, lambda n: files[n].encode())
        for name, item in [*(("tests/unit/test_" + k + ".py", v[1]) for k, v in wanted.items()),
                           *((k, v[1]) for k, v in web.items())]:
            self.assertIn(item, component_map.inputs(graph["edges"], [name]), name)
            self.assertNotIn(name, graph["issues"])
        for name, (_, reason) in gaps.items():
            self.assertEqual(graph["issues"].get("tests/unit/test_" + name + ".py"), [reason], name)
        self.assertEqual(graph["issues"]["web/meta.test.mjs"], ["computed file name"])
        for name in (*("tests/unit/test_" + name + ".py" for name in plain), "client.py"):
            self.assertNotIn(name, graph["edges"])
            self.assertNotIn(name, graph["issues"])
        # A module beside the reader comes first. Another one of this name matters only if sys.path changes.
        near = {"a/utils.py": "", "a/m.py": "import utils", "b/utils.py": "", "a/utils.js": "", "b/utils.js": "",
                "a/m.js": "import {x} from './utils.js'"}
        graph = component_map.analyze(near, lambda n: near[n].encode())
        self.assertEqual(graph["edges"], {"a/m.py": {"a/utils.py": "import"}, "a/m.js": {"a/utils.js": "import"}})
        # A folder with very many files would fill the plan. It stays a gap.
        many = {"data/%d.txt" % n: "" for n in range(201)}
        many["a.py"] = "walk_dir('data')"
        self.assertEqual(component_map.analyze(many, lambda n: many[n].encode())["issues"], {"a.py": ["large folder as input"]})

    def test_long_files_are_read_in_one_pass(self):
        import component_map
        import time
        # Each of these read its rest again at every word or sign, so one file could take minutes.
        for name, body, edges in (
                ("a.ts", "import {\n" + "  name,\n" * 300 + "} from './b.js'\n" + "export const A = 1\n" * 12000, {"b.js": "import"}),
                ("sum.py", "x = 'data/'" + " + 'b'" * 20000, {"data/b.ini": "resource"}),
                ("log.py", "fileConfig('long.ini')", {"long.ini": "resource"})):
            files = {name: body, "b.js": "", "data/b.ini": "", "long.ini": "a" * 200000}
            start = time.process_time()
            graph = component_map.analyze(files, lambda n: files[n].encode())
            self.assertLess(time.process_time() - start, 15, name)
            if name == "sum.py" and graph["issues"]:  # Newer Python versions refuse so long a sum. Then it has to be a gap.
                self.assertEqual(graph["issues"], {name: ["unreadable source"]})
            else:
                self.assertEqual(graph["edges"], {name: edges})
        for error in (RecursionError, MemoryError):
            with mock.patch("ast.parse", side_effect=error):
                graph = component_map.analyze({"a.py": ""}, lambda n: b"import b")
            self.assertEqual(graph["issues"], {"a.py": ["unreadable source"]})

    def test_usual_layouts_run_as_they_are(self):
        case = "import unittest\n%s\nclass Case(unittest.TestCase):\n def test_one(self): self.assertEqual(%s, 1)\n"
        for name, body in {
                # Helpers in the tests folder come before the modules of the project and of Python, as always.
                "checks/tests/__init__.py": "", "checks/tests/statistics.py": "near = 1\n", "checks/tests/unit/__init__.py": "",
                "checks/tests/unit/test_near.py": case % ("from statistics import near", "near"),
                "shop/__init__.py": "", "shop/price.py": "value = 1\n", "src/store/__init__.py": "value = 1\n",
                "backend/app.py": "value = 1\n", "node_modules/once/package.json": "{}",
                # A package of tests with a relative import, and a folder named like the product.
                "tests/__init__.py": "", "tests/factories.py": "row = 1\n",
                "tests/test_rows.py": case % ("from .factories import row", "row"),
                "tests/test_plain.py": case % ("import factories", "factories.row"),
                "tests/shop/__init__.py": "", "tests/shop/test_price.py": case % ("from shop.price import value", "value"),
                # One name in three places, beside the code, in test, with the other ending and in a hidden folder.
                "tests/unit/test_price.py": case % ("from shop.price import value", "value"),
                "shop/test_price.py": case % ("from .price import value", "value"),
                "shop/price_test.py": case % ("from shop.price import value", "value"),
                "test/test_store.py": case % ("from store import value", "value"),
                "backend/tests/test_app.py": case % ("from app import value", "value"),
                ".github/scripts/test_tool.py": case % ("value = 1", "value"),
                # None of these holds a test.
                "test/helpers.js": "export const a = 1", "blog/tests.py": "from django.test import TestCase\n# Later\n",
                "tests/test_base.py": "import unittest\nclass DataCase(unittest.TestCase):\n def connect(self): pass\n",
                "tests/test_names.py": "from models import Showcase, latest\n", "models.py": "Showcase = latest = 1\n"}.items():
            self.put(name, body)
        self.cli("init", "--goal", "Usual folders")
        plan = self.cli("plan")
        self.assertFalse(plan["missing"])
        self.assertEqual(len(plan["checks"]), 10)
        self.assertEqual(plan["components"]["without_tests"],
                         ["blog/tests.py", "test/helpers.js", "tests/test_base.py", "tests/test_names.py"])
        self.assertEqual(self.cli("test", "--trust", plan["candidate"])["status"], "tested")
        answer = self.cli("components", "--changed", "src/store/__init__.py")
        self.assertEqual(answer["affected_tests"], ["test/test_store.py"])
        self.assertEqual(list(answer["graph"]["edges"]), ["test/test_store.py"])
        self.assertEqual(len(answer["commands"]), 1)

    def test_a_file_that_cannot_run_is_named(self):
        import components
        import workspace as ws
        self.pair()
        self.cli("init", "--goal", "Edits in between")
        check = components.identifier("tests/test_left.py")
        body = (self.root / "tests/test_left.py").read_text()
        # While somebody types, the file keeps its check, and the run shows the mistake.
        self.put("tests/test_left.py", body + "def (:\n")
        self.assertIn(check, self.cli("plan")["checks"])
        self.put("tests/test_left.py", body + " def test_number(self): pass\n")
        self.put("request.txt", "Left")
        self.cli("start", "--task", "Left", "--mode", "MICRO")
        task = ws.read(self.root, ".loom/task.json")
        task.update(owner="writer", requirements=[dict(id="R-1", source="request.txt", text="Left", expect="Seven", check=check)],
                    packages=[dict(worker="alice", paths=["left.py"], components=["left"])], decisions={"R-1": "Left"})
        ws.save(self.root, ".loom/task.json", task)
        proc = subprocess.run([sys.executable, "-I", "-B", "-X", "utf8", SCRIPTS / "loomix.py", "--root", self.root, "e1"],
                              capture_output=True)
        self.assertEqual(proc.returncode, 2)
        self.assertIn(b"R-1 names the check of tests/test_left.py. This file cannot run on its own now", proc.stderr)
        (self.root / ".loom/task.json").unlink()
        # An edit of a page is no reason to change a setting.
        self.put("tests/test_left.py", body)
        self.put("README.md", "One\n")
        self.cli("adapt", "--apply")
        self.cli("preflight", "--snapshot", "--trust", self.cli("plan")["candidate"])
        self.put("README.md", "Two\n")
        self.put("left.py", "from lib import number\nlabel = 1\n")
        answer = str(self.cli("preflight"))
        self.assertIn("No setting is needed", answer)
        self.assertNotIn("preflight.areas", answer)

    def test_product_files_need_no_test_runner(self):
        self.pair()
        self.put("store/mutations.js", "export const add = 1")
        self.put("graphql/mutations.py", "value = 1")
        self.put("app/testimonials.py", "class Testimonial(Model): pass")
        self.put("app/testing.py", "value = 1")
        self.put("tests/test_data.py", "from typing import NamedTuple\nclass Row(NamedTuple):\n    a: int\n")
        self.cli("init", "--goal", "Ordinary names")
        plan = self.cli("plan")
        self.assertFalse(plan["missing"])
        self.assertEqual(sorted(plan["checks"])[0][:15], "unit-test_left-")
        for name in ("./left.py", str(self.root / "left.py")):
            self.assertEqual(self.cli("components", "--changed", name)["affected_tests"], ["tests/test_left.py"])
        self.put("package.json", json.dumps(dict(name="a", scripts=dict(
            test='echo "Error: no test specified" && exit 1'))))
        self.cli("adapt", "--apply")
        self.assertEqual(self.cli("plan")["missing"], ["node"])
        (self.root / "package.json").unlink()
        self.cli("adapt", "--apply")
        # What can hold a test or a mutation tool still asks for a runner, and the plan names it.
        for name, text in (("tests/test_plain.py", "def test_a(): assert True\n"),
                           ("tests/test_child.py", "from base import Checks\nclass Child(Checks): pass\n"),
                           ("tests/test_star.py", "from left import *\n"), ("tools/mutate.py", "value = 1"),
                           ("tests/test_smoke.py", "import left\nassert left.number == 7\n"),
                           ("tests/test_made.py", "from left import build\nLeftCase = build(7)\n"),
                           ("tests/test_taken.py", "from left import LeftTests\n"),
                           ("tests/test_gutted.py", "import unittest\nclass Case(unittest.TestCase): pass\n"),
                           ("app/testparser.py", "import unittest\ndef test_a(): pass\n"),
                           ("tests/__init__.py", "import unittest\nclass Case(unittest.TestCase):\n def test_a(self): pass\n"),
                           ("test/loose.js", "describe('a', () => {})")):
            self.put(name, text)
            self.assertIn(name, str(self.cli("plan")["missing"]), name)
            (self.root / name).unlink()

    def test_only_a_certain_helper_needs_no_runner(self):
        import ast
        import components
        head = "import unittest\nfrom unittest import TestCase\n"
        case = "class Data(unittest.TestCase):\n def connect(self): pass\n"

        def idle(text, shared=True):
            return components.idle(ast.parse(head + text), lambda module: shared and module.split(".")[0] in ("", "shared"))
        for text in ("", "'Text'", case + " maxDiff = None", case + "class More(Data):\n def a(self): pass", "ROOT = Path(__file__).parent\nfaker = Faker()\nT = TypeVar('T')",
                     "from typing import NamedTuple\nclass Row(NamedTuple):\n a: int", "@fixture\ndef client(): return 1",
                     "try:\n import json\nexcept ImportError:\n json = None", "@dataclass\nclass Row:\n a: int = 1",
                     "from fastapi.testclient import TestClient\nclass Fake(TestClient):\n def get(self): pass",
                     "from shared import helper, LIMIT", "from django.test import TestCase, SimpleTestCase"):
            self.assertTrue(idle(text), text)
        for text in ("def test_a(): pass", "load_tests = shared.build", "from shared import load_tests", "from shared import *",
                     "from shared import Parser", "from .near import Parser", "import shared\nParser = shared.Parser",
                     "Parser = build(1)", "ParserTest = shared.Parser", "class Parser(TestCase): pass",
                     "import shared\nclass Parser(shared.Base):\n def connect(self): pass",
                     "class Parser(near.ConformanceTests):\n def connect(self): pass",
                     case + " test_a = check(1)", case + " vars()['test_a'] = check", case + "Data.test_a = check",
                     case + "setattr(Data, 'test_a', check)", "@cases\n" + case,
                     case.replace("TestCase)", "TestCase, metaclass=Cases)"),
                     "globals()['Parser'] = type('Parser', (TestCase,), {})", "assert value", "if value:\n assert value",
                     "raise ValueError", "for row in rows: pass", "shared.check(1)"):
            self.assertFalse(idle(text), text)
        self.assertTrue(idle("from shared import Showcase", shared=False))

    def test_work_without_a_task_can_finish(self):
        self.pair()
        self.cli("init", "--goal", "No task")
        key = self.cli("plan")["candidate"]
        self.assertEqual(self.cli("qualify", "--trust", key)["status"], "qualified")
        self.assertEqual(self.cli("seal")["status"], "verified")
        self.assertEqual(len(self.cli("verify")["checks"]), 2)

    def test_unit_stands_for_the_whole_default_suite(self):
        import components
        import final_scope
        import workspace as ws
        self.pair()
        (self.root / "tests/test_right.py").rename(self.root / "right.txt")
        self.cli("init", "--goal", "Names stay")
        cfg = ws.config(self.root)
        self.assertEqual([c["id"] for c in cfg["checks"]], ["unit"])
        alone = components.identifier("tests/test_left.py")
        self.assertEqual(components.proofs(cfg, alone), ["unit"])
        (self.root / "right.txt").rename(self.root / "tests/test_right.py")
        cfg = ws.config(self.root)
        ids = [c["id"] for c in cfg["checks"]]
        self.assertEqual((len(ids), components.proofs(cfg, "unit"), components.proofs(cfg, alone)), (2, ids, [alone]))
        p = dict(checks=ids, obligations=["regression"], task=dict(requirements={"R": "unit"}))
        self.assertEqual(final_scope.select(p, cfg, {"left.py"})[0], "all-affected")
        self.assertEqual(components.proofs(dict(checks=[]), "lint"), ["lint"])

    def test_a_large_project_keeps_its_plan_short(self):
        self.pair()
        for number in range(40):
            self.put("App/View%d.swift" % number, "import SwiftUI")
        self.cli("init", "--goal", "Many views")
        rows = self.cli("plan", "--brief")["components"]["question"]["uncertainty"]
        self.assertEqual(len(rows), 13)
        self.assertIn("28 more", rows[-1])
        self.assertEqual(len(self.cli("components")["graph"]["issues"]), 40)

    def test_an_import_keeps_the_snapshot(self):
        self.pair()
        self.cli("init", "--goal", "Edit imports")
        self.cli("preflight", "--snapshot", "--trust", self.cli("plan")["candidate"])
        self.put("left.py", "import right\nfrom lib import number\n")
        result = self.cli("preflight")
        self.assertIsNone(result["relevance"]["fallback"])
        self.assertEqual([name[:15] for name in result["selected"]], ["unit-test_left-"])

    def test_only_an_unread_test_file_concerns_its_own_check(self):
        import final_scope
        import workspace as ws
        self.pair()
        self.cli("init", "--goal", "Edit a test")

        def select(name):
            cfg = ws.config(self.root)
            checks = [c["id"] for c in cfg["checks"]]
            left = next(k for k in checks if "left" in k)
            return final_scope.select(dict(checks=checks, obligations=["regression"],
                                           task=dict(requirements={"R": left})), cfg, {name})
        reason, info = select("tests/test_left.py")
        self.assertEqual((reason, [name[:16] for name in info["excluded"]]), ("mapped", ["unit-test_right-"]))
        self.assertEqual(select("tests/__init__.py")[0], "unknown-input-or-empty-diff")
        self.put("tests/test_right.py", "import test_left\n" + (self.root / "tests/test_right.py").read_text())
        self.assertEqual(select("tests/test_left.py")[0], "control-change")

    def test_node_results_have_their_own_reasons(self):
        import os
        if os.name == "nt":
            self.skipTest("Uses a shell script in place of Node")
        name = "web/a.test.mjs"
        self.put(name, "")
        folder = self.root / "bin"

        def run():
            return subprocess.run([sys.executable, "-I", "-B", SCRIPTS / "adapter.py", "node-test", name], cwd=self.root,
                                  capture_output=True, env=dict(os.environ, PATH=str(folder)))
        self.assertEqual(run().returncode, 23)
        totals = dict(tests=1, **{"pass": 1}, fail=0, cancelled=0, skipped=0, todo=0)
        for case, change, code in (("a case", {}, 0), (name, {}, 22), ("a case", dict(skipped=1, **{"pass": 0}), 20),
                                   (name, dict(skipped=1, **{"pass": 0}), 20)):
            lines = ["ok 1 - " + case, *("# %s %d" % row for row in dict(totals, **change).items())]
            self.put("bin/node", "#!/bin/sh\n" + "".join("echo '%s'\n" % line for line in lines))
            (folder / "node").chmod(0o755)
            self.assertEqual(run().returncode, code, (case, change))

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

    def finish_pair(self, count, also=None):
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
        wanted = [c["id"] for c in ws.config(self.root)["checks"] if c["argv"][-1] in ("test_left.py", also)]
        for task in ("First", "Second"):
            self.cli("start", "--task", task, "--mode", "FAST")
            t = ws.read(self.root, flow.TASK)
            t.update(owner="writer", requirements=[dict(id="R-1", source="request.txt", text="Change left",
                     expect="Return seven", check=key)], decisions={"R-1": "Exercise left"},
                     packages=[dict(worker="alice", paths=["left.py", "extra.py", "tests/test_extra.py"],
                                    components=["left"])])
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
                if not also:
                    # A new module, import or test is ordinary work inside the approved package.
                    self.put("extra.py", "import left\nvalue = 1\n")
                    self.put("tests/test_extra.py", "import unittest, extra\nclass Case(unittest.TestCase):\n"
                             " def test_value(self): self.assertEqual(extra.value, 1)\n")
                    self.assertEqual(len(self.cli("plan")["checks"]), count + 1)
                    self.assertEqual(self.cli("status")["next"], "admit review")
                    for name in ("extra.py", "tests/test_extra.py"):
                        (self.root / name).unlink()
                test_flow.Work.finish(self)
                self.cli("archive", "--task", task, "--reason", "Verified")
            else:
                self.assertEqual(result["components"]["affected_tests"],
                                 ["tests/test_left.py", *(["tests/" + also] if also else [])])
                self.assertEqual(result["checks"], wanted, result.get("final_scope"))
                test_flow.Work.finish(self)
