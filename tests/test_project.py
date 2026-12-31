import json
from pathlib import Path
import os
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE/"tests"))
sys.path.insert(0, str(BASE/"scripts"))
from freeze_fixture import freeze, reopen
from profiles import discover
import workspace

TEST = """import sys,json
m = json.load(sys.stdin)
if 'routes' in m:
    print(json.dumps([['done' if e=='stop' else 'ready' for e in r] for r in m['routes']]))
else:
    print(json.dumps({'passed':1,'failed':0,'skipped':0}))
"""


class Cases(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root = Path(t.name).resolve()/"Новий проєкт"
        self.root.mkdir()
        self.cfg = self.root/".loom/project.json"
        home = patch.dict(os.environ, HOME=t.name, USERPROFILE=t.name)
        home.start()
        self.addCleanup(home.stop)

    def cli(self,*args,fail=False,env=None):
        p = subprocess.run([sys.executable,"-I","-B",str(BASE/"scripts/loom.py"),
                            "--root",str(self.root),*args], capture_output=True, timeout=20, env=env)
        self.assertNotIn(b'Traceback',p.stderr)
        if fail:
            self.assertNotEqual(p.returncode,0,args)
            return p.stderr
        else:
            self.assertEqual(p.returncode,0,(args,p.stderr))
            return json.loads(p.stdout)

    def setup_project(self,level="standard",model=False):
        self.program = self.root/"check.py"
        self.program.write_text(TEST)
        self.cli("init","--goal","Track output","--level",level)
        cfg = self.load()
        check = dict(id="probe",argv=["{python}","-I","check.py"],
                     covers=self.cli("plan")["obligations"])
        cfg["checks"]=[check]
        if model:
            cfg["models"]=[dict(id="state",argv=check["argv"],
                graph=dict(name="queue",states=["ready","done"],initial="ready",terminal=["done"],
                           edges=[["ready","retry","ready",True],["ready","stop","done",True]]))]
        self.store(cfg)
        return self.cli("plan")["candidate"]

    def load(self):
        return json.loads(self.cfg.read_bytes())

    def store(self,cfg):
        self.cfg.write_bytes(json.dumps(cfg).encode())

    def test_profiles(self):
        d=discover(["app/src/main/res/raw/watchface.xml","companion/build.gradle.kts",
                    "prototype/package.json","prototype/ui.tsx","tools/build.py",
                    "companion/AGENTS.md","docs/upstream/AGENTS.md","vendor/Package.swift",
                    "docs/sample/watchface.xml","tests/fixtures/api.php"])
        self.assertEqual(set(d["signals"]),{"wff","android","web","mobile","node","python"})
        self.assertEqual(d["rules"],["companion/AGENTS.md","docs/upstream/AGENTS.md"])
        self.assertEqual(d["modules"],["companion","prototype"])
        self.assertNotIn("macos",discover(["Package.swift"])["signals"])
        for file in ["SettingsWindow.swift","PreferencesWindow.xib","AboutWindowController.swift"]:
            self.assertIn("macos",discover([file])["signals"])
        self.assertEqual(set(discover(["en.strings","home.html","image.webp"])["signals"]),
                         {"web","media","localization"})

    def test_initial_and_drift(self):
        self.cli("inspect")
        self.assertEqual(list(self.root.iterdir()),[])
        agents=self.root/"AGENTS.md"
        prior="Правила користувача\r\n".encode()
        agents.write_bytes(prior)
        self.cli("init","--profile","delivery","--level","light")
        self.assertTrue(agents.read_bytes().startswith(prior))
        self.cli("init",fail=True)
        self.assertEqual(self.cli("plan")["level"],"critical")
        self.cli("audit",fail=True)
        self.cli("doctor")
        (self.root/"new.php").touch()
        self.cli("plan",fail=True)
        self.assertTrue(self.cli("adapt")["changed"])
        self.cli("plan",fail=True)
        before=self.cfg.read_bytes()
        self.cli("adapt","--apply")
        self.assertEqual(self.cfg.read_bytes(),before)
        self.assertIn("php",self.cli("plan")["profiles"])

    def test_interrupted_init(self):
        old=workspace.replace
        def simulate(root,name,data):
            if name=="AGENTS.md":
                raise OSError()
            old(root,name,data)
        with patch.object(workspace,"replace",simulate),self.assertRaises(OSError):
            workspace.init(self.root,[],"",None)
        self.assertEqual(list(self.root.iterdir()),[])

    def test_reserved_link(self):
        other=self.root/"AGENTS.md"
        other.write_bytes(b"keep")
        os.link(other,self.root.parent/"linked")
        self.cli("init",fail=True)
        self.assertEqual(other.read_bytes(),b"keep")

    def test_no_automatic_execution(self):
        self.setup_project()
        self.program.write_text("open('sentinel','w').close()")
        for mode in ("plan","inspect","audit","doctor","report"):
            self.cli(mode)
        self.cli("qualify","--trust","stale",fail=True)
        self.assertFalse((self.root/"sentinel").exists())

    def test_trace_and_review(self):
        key=self.setup_project("strict",True)
        self.cli("test","--trust",key,fail=True)
        freeze(self.cli, self.cli("plan"))
        self.cli("test","--trust",key)
        self.cli("seal",fail=True)
        result=self.cli("qualify","--trust",key)
        self.assertEqual(result["models"]["state"]["pairs"],2)
        self.assertGreater(result["models"]["state"]["steps"],100)
        self.cli("seal",fail=True)
        args=["--reviewer","fixture","--finding","retested last case"]
        self.cli("review","--candidate","wrong",*args,fail=True)
        self.cli("review","--candidate",key,*args)
        self.cli("seal")
        self.cli("verify")
        self.cli("release",fail=True)
        self.assertEqual(self.cli("report")["status"],"verified")
        reopen(self.cli, "Regenerate the fixture evidence for the current model.")
        freeze(self.cli, self.cli("plan"))
        self.cli("qualify","--trust",key)
        self.cli("verify",fail=True)
        self.cli("seal",fail=True)
        self.program.write_text(TEST.replace("'done'","'oops'"))
        reopen(self.cli, "Recheck the changed model adapter for the terminal state.")
        changed = self.cli("plan")
        freeze(self.cli, changed)
        error = self.cli("qualify","--trust",changed["candidate"],fail=True)
        self.assertIn(b"State trace mismatch", error)

    def test_incomplete(self):
        key=self.setup_project()
        cfg=self.load()
        cfg["checks"][0]["covers"]=[]
        self.store(cfg)
        self.cli("qualify","--trust",self.cli("plan")["candidate"],fail=True)
        cfg["checks"][0]["covers"]=["python","regression"]
        self.store(cfg)
        for edit in ("'passed':0","'passed':True","'passed':1.0","'passed':1,'passed':2"):
            if edit.endswith(":2"):
                self.program.write_text("print('{\"passed\":1,\"passed\":2,\"failed\":0,\"skipped\":0}')")
            else:
                self.program.write_text(TEST.replace("'passed':1",edit))
            self.cli("qualify","--trust",self.cli("plan")["candidate"],fail=True)
        for bad in [TEST.replace("'skipped':0","'skipped':1"), TEST+"raise SystemExit(1)",
                    "pass", TEST+"open('surprise','w').close()"]:
            self.program.write_text(bad)
            self.cli("qualify","--trust",self.cli("plan")["candidate"],fail=True)

    def test_changed_evidence(self):
        key=self.setup_project()
        self.cli("qualify","--trust",key)
        self.cli("seal")
        self.cli("verify")
        self.program.write_text(TEST+"\n")
        self.cli("verify",fail=True)
        self.program.write_text(TEST)
        evidence=self.cfg.parent/"local"/(key+".json")
        obj=json.loads(evidence.read_bytes())
        obj["record"]["checks"]={}
        evidence.write_text(json.dumps(obj))
        self.cli("verify",fail=True)
        self.cli("seal",fail=True)

    def test_upgrade(self):
        self.setup_project()
        lock=self.cfg.parent/"lock.json"
        obj=json.loads(lock.read_bytes())
        obj["engine"]="old"
        lock.write_text(json.dumps(obj))
        self.cli("adapt","--apply",fail=True)
        self.cli("upgrade","--apply")
        self.cli("plan")
        self.cli("rollback","--apply")
        self.assertEqual(json.loads(lock.read_bytes()),obj)
        self.cli("plan",fail=True)

    def test_upgrade_preserves_legacy_project_and_custom_rules(self):
        # A standalone 3.x project, independent of how the new init seeds a project.
        self.cfg.parent.mkdir()
        self.store(dict(goal="Retain rules", profiles=[], floor="standard",
                        checks=[], models=[], artifacts=[]))
        settings = self.cfg.read_bytes()
        binding = self.root / "AGENTS.md"
        legacy = (
            b"\xef\xbb\xbfCustom rules\r\n"
            b"<!-- loom-lite:start -->\r\n"
            b"## Loom Lite\r\n"
            b"Apply the trusted loom-lite skill automatically to this project. Start with\r\n"
            b".loom/project.json and the installed scripts/loom.py plan. Follow local and\r\n"
            b"nested rules first. Inspect new modules before adapting. Preserve stronger\r\n"
            b"native checks. Run only reviewed offline checks in an isolated copy.\r\n"
            b"Missing evidence blocks acceptance. Never infer permission for live effects.\r\n"
            b"<!-- loom-lite:end -->\r\nAdditional instructions\r\n"
        )
        binding.write_bytes(legacy)
        lock = self.cfg.parent / "lock.json"
        before = dict(
            version="3.4.0", engine="0" * 64, count=1, paths=workspace.digest(["AGENTS.md"]),
            discovery=dict(signals={"custom": "manual"}, modules=[], rules=["AGENTS.md"],
                           languages=[], hints=[]),
        )
        lock.write_text(json.dumps(before))
        self.assertTrue(self.cli("upgrade")["changed"])
        self.cli("upgrade", "--apply")
        self.cli("plan")
        self.cli("route", "change")
        env = {key: os.environ[key] for key in ("SYSTEMROOT", "WINDIR") if key in os.environ}
        env.update(HOME=str(self.root.parent), USERPROFILE=str(self.root.parent), PATH="")
        bind = ("agents", "--agent", "codex", "--bind", "--apply")
        self.assertFalse(self.cli(*bind, env=env)["applied"])
        self.assertEqual(binding.read_bytes(), legacy)
        self.assertEqual(self.cfg.read_bytes(), settings)
        for invalid in (legacy + b"<!-- loomix-harness:start -->", legacy.replace(b"Never", b"Always")):
            binding.write_bytes(invalid)
            self.cli("plan", fail=True)
            self.cli("route", "change", fail=True)
            self.cli(*bind, fail=True, env=env)
            self.assertEqual(binding.read_bytes(), invalid)

    def test_init_refuses_reserved_markers_even_if_incomplete(self):
        rule = self.root / "AGENTS.md"
        for marker in (b"<!-- loom-lite:end -->", b"<!-- loomix-harness:start -->"):
            rule.write_bytes(marker)
            with self.assertRaises(ValueError):
                workspace.init(self.root, [], "", None)
            self.assertEqual(rule.read_bytes(), marker)
            self.assertFalse(self.cfg.parent.exists())

    def test_release(self):
        artifact=self.root/"bundle.bin"
        artifact.write_bytes(b"package")
        self.setup_project("release")
        self.cli("audit",fail=True)
        cfg=self.load()
        cfg["artifacts"]=["bundle.bin"]
        self.store(cfg)
        plan = self.cli("plan")
        key = plan["candidate"]
        freeze(self.cli, plan)
        self.cli("qualify","--trust",key)
        self.cli("review","--candidate",key,"--reviewer","qa","--finding","checked package on fixture")
        self.cli("seal")
        self.assertIn("bundle.bin",self.cli("release")["artifacts"])
        artifact.write_bytes(b"Package")
        self.cli("release",fail=True)

    def test_empty_bound_project(self):
        self.cli("init","--goal","Unspecified")
        self.assertEqual(self.cli("plan")["profiles"],["custom"])

    def test_concurrent_qualification(self):
        import time
        self.setup_project()
        self.program.write_text("""from pathlib import Path
import time
local = Path('.loom/local')
with (local/'entered').open('x'):
    for _ in range(600):
        if (local/'proceed').exists():
            break
        time.sleep(.02)
    else:
        raise SystemExit(1)
""" + TEST)
        key = self.cli("plan")["candidate"]
        args = ("qualify","--trust",key)
        local = self.cfg.parent/"local"
        child = subprocess.Popen([sys.executable,"-I","-B",str(BASE/"scripts/loom.py"),
                                  "--root",str(self.root),*args], stdout=subprocess.DEVNULL)
        try:
            for _ in range(500):
                if (local/"entered").exists():
                    break
                time.sleep(.01)
            self.assertTrue((local/"entered").exists())
            result = subprocess.run([sys.executable,"-I","-B",str(BASE/"scripts/loom.py"),
                                     "--root",str(self.root),*args],capture_output=True,timeout=6)
            self.assertIn(b"busy",result.stderr)
        finally:
            (local/"proceed").touch()
            child.wait(timeout=6)
        self.assertEqual(child.returncode,0)
        self.cli("seal")
        self.cli(*args,fail=True)
        self.cli("verify",fail=True)

    def test_override_and_native(self):
        other=self.root/"AGENTS.override.md"
        other.write_bytes(b"existing")
        self.cli("init")
        self.assertTrue(other.read_bytes().startswith(b"existing"))
        self.assertIn(b"loomix-harness:start", other.read_bytes())
        self.assertIn(b"## Loomix Harness", other.read_bytes())
        self.assertIn(b"trusted loomix-harness skill", other.read_bytes())
        self.assertFalse((self.root/"AGENTS.md").exists())
        self.cli("plan")
        self.assertNotIn("native",discover(["footools/acceptance.py"])["signals"])
        self.assertIn("native",discover(["sub/tools/acceptance.py"])["signals"])
        self.assertEqual(discover(["tests/AGENTS.md"])["rules"],["tests/AGENTS.md"])

    def test_unicode_events(self):
        self.setup_project("strict",True)
        cfg=self.load()
        cfg["models"][0]["graph"]["edges"][1][1]="завершити"
        self.program.write_bytes(TEST.replace("'stop'","'завершити'").encode())
        self.store(cfg)
        plan = self.cli("plan")
        freeze(self.cli, plan)
        self.cli("qualify","--trust",plan["candidate"])

    # Everyday changes of a connected project

    def git(self,*args):
        env={k:v for k,v in os.environ.items() if not k.upper().startswith("GIT_")}
        env.update(GIT_CONFIG_NOSYSTEM="1",GIT_CONFIG_GLOBAL=os.devnull)
        return subprocess.run(["git","-c","user.name=fixture","-c","user.email=fixture@example.invalid",
                               "-c","core.autocrlf=false",*args],cwd=self.root,env=env,
                              capture_output=True,text=True,timeout=30)

    def committed(self):
        self.setup_project()
        self.git("init","-q","-b","main")
        self.git("add","-A")
        self.git("commit","-qm","start")

    def test_an_ordinary_new_file_needs_no_adapt(self):
        self.committed()
        lock=(self.root/".loom/lock.json").read_bytes()
        before=self.cli("plan")
        (self.root/"helper.py").write_bytes(b"x=1")
        after=self.cli("plan")
        # The candidate still contains the file, so no evidence or review of the old one remains.
        self.assertNotEqual(after["candidate"],before["candidate"])
        self.assertEqual(after["files"],before["files"]+1)
        self.assertEqual(self.cli("route","change","--with-plan")["plan"]["candidate"],after["candidate"])
        self.cli("test","--trust",before["candidate"],fail=True)
        self.cli("test","--trust",after["candidate"])
        self.assertEqual((self.root/".loom/lock.json").read_bytes(),lock)
        # Two branches with one new file each no longer meet in the lock.
        self.git("switch","-qc","one")
        self.git("add","-A")
        self.git("commit","-qm","one")
        self.git("switch","-qc","two","main")
        (self.root/"other.py").write_bytes(b"x=2")
        self.git("add","-A")
        self.git("commit","-qm","two")
        self.assertEqual(self.git("merge","-q","--no-edit","one").returncode,0)
        self.cli("plan")

    def test_a_new_technology_module_or_rule_file_still_needs_adapt(self):
        self.committed()
        for name,word in (("site/index.php","php"),("service/pyproject.toml","service"),("docs/AGENTS.md","docs/AGENTS.md"),
                          ("src/telegram_bot.py","telegram")):
            with self.subTest(name=name):
                path=self.root/name
                path.parent.mkdir(exist_ok=True)
                path.write_bytes(b"x")
                for command in (("plan",),("route","change")):
                    text=self.cli(*command,fail=True).decode()
                    self.assertIn(word,text)
                    self.assertIn(name,text)
                    self.assertIn("adapt --apply",text)
                path.unlink()
        # The cause has a name after a commit too.
        (self.root/"page.php").write_bytes(b"x")
        self.git("add","-A")
        self.git("commit","-qm","page")
        self.assertIn(b"page.php",self.cli("plan",fail=True))
        self.cli("adapt","--apply")
        self.cli("plan")

    def test_a_conflicted_lock_names_the_way_out(self):
        self.committed()
        for branch,name in (("one","one.php"),("two","two.sql")):
            self.git("switch","-qc",branch,"main")
            (self.root/name).write_bytes(b"x")
            self.cli("adapt","--apply")
            self.git("add","-A")
            self.git("commit","-qm",branch)
        self.assertNotEqual(self.git("merge","-q","--no-edit","one").returncode,0)
        text=self.cli("plan",fail=True).decode()
        self.assertIn("merge conflict",text)
        self.assertEqual(self.cli("route","change",fail=True).decode(),text)
        self.git("checkout","--ours","--",".loom/lock.json")
        self.cli("adapt","--apply")
        self.assertLess({"php","persistence"},set(self.cli("plan")["profiles"]))

    def test_wrong_place_and_wrong_order_have_an_answer(self):
        for command in (("plan",),("status",)):
            self.assertIn(b"Run init",self.cli(*command,fail=True))
        self.setup_project()
        text=self.cli("plan","--session","private-name",fail=True)
        self.assertIn(b"Put --session before the command",text)
        self.assertNotIn(b"Put",self.cli("plan","--sessions","x",fail=True))
        self.cfg.write_bytes(b'{\n "goal": "x",\n "checks" []\n}')
        self.assertIn(b"project.json is not valid JSON at line 3",self.cli("plan",fail=True))

    def test_init_adds_only_a_check_that_can_run(self):
        tests=self.root/"tests"
        tests.mkdir()
        (tests/"test_a.py").write_bytes(b"# converted from unittest.TestCase\ndef test_one():\n    assert True\n")
        self.cli("init","--goal","Plain functions")
        self.assertEqual(self.load()["checks"],[])
        self.assertIn("test adapter",self.cli("plan")["missing"])

    def test_init_recognizes_test_methods_with_an_imported_base(self):
        tests = self.root / "tests"
        tests.mkdir()
        (self.root / "app.py").write_bytes(b"answer = 1\n")
        (tests / "support.py").write_bytes(b"from unittest import TestCase\nclass Fixture(TestCase): pass\n")
        (tests / "test_a.py").write_bytes(b"from support import Fixture\nclass Draft(Fixture):\n"
                                           b"    def test_one(self): self.assertTrue(True)\n")
        self.cli("init", "--goal", "Class methods")
        self.assertEqual([c["id"] for c in self.load()["checks"]], ["unit"])
        self.cli("test", "--trust", self.cli("plan")["candidate"])

    @unittest.skipIf(os.name=="nt","Links need a privilege on Windows")
    def test_an_ignored_link_stays_outside(self):
        self.committed()
        outside=self.root.parent/"outside"
        outside.mkdir()
        (self.root/"data").symlink_to(outside,target_is_directory=True)
        for command in ("plan","route"):
            args=("change",) if command=="route" else ()
            self.assertIn(b"data",self.cli(command,*args,fail=True))
        key=None
        (self.root/".gitignore").write_bytes(b"/data\n")
        key=self.cli("plan")["candidate"]
        (outside/"x.py").write_bytes(b"changed")
        self.assertEqual(self.cli("plan")["candidate"],key)
        # A tracked link is an input and stays refused.
        self.git("add","-f","data")
        self.assertIn(b"data",self.cli("plan",fail=True))

    def test_pictures_and_words_give_no_technical_hints(self):
        self.assertEqual(discover(["assets/telegram.svg","i18n/browser_page.strings","notes/sqlite.md",
                                   "assets/desktop.png","styles/desktop_theme.css"])["hints"],[])
        for name in ("src/telegram_bot.py","app/telegram/run.js","browser_pool.py","store/sqlite_cache.py","data/app.sqlite",
                     "telegram.yaml","playwright.config.ts","src/desktop.py"):
            self.assertTrue(discover([name])["hints"],name)
