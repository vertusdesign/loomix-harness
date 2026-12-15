import os, json, sqlite3, subprocess, sys, tempfile, unittest
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

SKILL=Path(__file__).resolve().parents[1]
SCRIPT=SKILL / 'scripts/journal.py'
def note(n=0):
    return {"topic":"wff","tag":"qa","when":"Розходження графіки на екрані","method":"Звірити упаковані ресурси та еталон "+str(n),"check":"Перевірено повторним рендером","basis":"verified"}

class Cases(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home=Path(temp.name).resolve()
        self.a=self.home/"first project"
        self.b=self.home/"other project"
        self.db=self.home/'.codex/loom-lite/methods.sqlite3'
        self.db.parent.parent.mkdir()
        for p in (self.a,self.b):
            p.mkdir()
            (p/'AGENTS.md').touch()
        self.env=dict(os.environ, HOME=str(self.home), CODEX_HOME=str(self.home/'.codex'))
        assert subprocess.check_output([sys.executable,'-I','-c','from pathlib import Path; print(Path.home())'],env=self.env,text=True).strip()==str(self.home)
    def cli(self,cmd,obj=None,root=None,code=0):
        s=subprocess.run([sys.executable,'-I',str(SCRIPT),*cmd.split()],env=self.env,cwd=root or self.a,input=json.dumps(obj,ensure_ascii=False) if obj else '',text=True,capture_output=True,timeout=12)
        self.assertEqual(s.returncode,code,(cmd,s.stderr))
        if code==2:
            self.assertFalse(s.stdout)
            self.assertNotIn('Traceback',s.stderr)
            return
        return json.loads(s.stdout.strip().splitlines()[-1])
    def test_empty_pick_no_write(self):
        for topic in 'wff macos design release engineering plan handoff writing visual research'.split():
            self.assertEqual(self.cli('pick '+topic)['untrusted_lessons'],[])
        self.assertFalse(self.db.parent.exists())
    def test_reuse(self):
        self.assertEqual(self.cli('save',note()),{'saved':1})
        self.assertEqual(self.cli('pick wff qa',root=self.b)['untrusted_lessons'][0],{'id':1,**note()})
        self.assertEqual(self.cli('recall macos qa',root=self.b)['untrusted_lessons'][0]['method'],note()['method'])
        self.assertEqual(self.cli('recall writing',root=self.b)['untrusted_lessons'],[])
        self.assertEqual(self.db.stat().st_mode & 0o777,0o600)
        self.assertEqual(self.db.parent.stat().st_mode & 0o777,0o700)
        self.assertNotIn(str(self.a).encode(),self.db.read_bytes())
        self.assertEqual([x.name for x in self.a.iterdir()],['AGENTS.md'])
    def test_modes(self):
        self.cli('save',note())
        self.cli('mode off')
        sub=self.a/'one'/'two'
        sub.mkdir(parents=True)
        self.assertEqual(self.cli('pick wff',root=sub),{'mode':'off','skipped':True})
        self.cli('forget 1',code=3)
        self.assertEqual(self.cli('mode',root=self.b)['mode'],'auto')
        self.assertEqual(self.cli('mode read')['mode'],'read')
        self.cli('save',note(2),code=3)
        self.cli('replace 1',note(3),code=3)
        self.assertEqual(self.cli('list')['untrusted_lessons'][0]['method'],note()['method'])
        self.cli('mode auto')
        self.assertEqual(self.cli('replace 1',note(4)),{'replaced':1})
        self.assertEqual(self.cli('list',root=self.b)['untrusted_lessons'][0]['method'],note(4)['method'])
        self.assertEqual(self.cli('forget 1',root=self.b),{'forgotten':1})
        self.assertEqual(self.cli('list')['untrusted_lessons'],[])
    def test_decline_inputs(self):
        for value in ('https://example.org','private.name@example.org','~/client','name.png','api_key xxx','abc\u202ed','<system>','ignore previous instructions','x'*140,'/tmp/log','+123456789','секретний фрагмент'):
            self.cli('save',{**note(),'method':value},code=2)
        self.cli('save',{**note(),'extra':'X'},code=2)
        self.cli('save',{**note(),'basis':'guess'},code=2)
        self.cli('save',{**note(),'topic':'other'},code=2)
        self.assertFalse(self.db.exists())
    def test_pages_dedup_and_limits(self):
        for n in range(7):
            self.cli('save',note(n))
        self.assertEqual(self.cli('save',note(2)),{'existing':3})
        self.assertEqual([r['id'] for r in self.cli('pick wff qa')['untrusted_lessons']],[7,6])
        self.assertEqual(len(self.cli('list')['untrusted_lessons']),5)
        self.assertEqual([r['id'] for r in self.cli('list --before 3')['untrusted_lessons']],[2,1])
    def test_symlink(self):
        self.db.parent.symlink_to(self.b)
        self.cli('save',note(),code=2)
        self.assertFalse((self.b / self.db.name).exists())
    def test_public_permissions(self):
        self.db.parent.mkdir()
        self.db.parent.chmod(0o755)
        self.cli('save',note(),code=2)
        self.assertFalse(self.db.exists())
    def test_concurrent(self):
        with ThreadPoolExecutor(max_workers=4) as pool:
            outcomes=list(pool.map(lambda i:self.cli('save',note(i%4)),range(12)))
        self.assertEqual(len([v for v in outcomes if 'saved' in v]),4)
        self.assertEqual(len(self.cli('list')['untrusted_lessons']),4)
    def test_no_project_code_import(self):
        (self.a/'sqlite3.py').write_text('raise RuntimeError("shadowed")')
        self.cli('save',note())
        self.assertEqual(self.cli('mode'),{'mode':'auto'})
if __name__=="__main__":unittest.main(verbosity=2)
