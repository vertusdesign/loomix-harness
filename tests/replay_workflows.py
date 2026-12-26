"""Offline pilot. Compare serial fresh diagnostics with isolated parallel checks and reuse.

Run from a reviewed source checkout using python -I -B -X utf8 tests/replay_workflows.py.
No external models, private project data or simulated delays. Counters cover this fixture only.
"""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HOME = Path(__file__).resolve().parents[1]
CLI = HOME / "scripts/loomix.py"

# Every final run executes all three tests, including the negative controls.
CHECK = r'''
from pathlib import Path
import copy, json, sys
from html.parser import HTMLParser
sys.path.insert(0, str(Path.cwd()))
import design_system as ds

class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids, self.refs = set(), []
    def handle_starttag(self, tag, attrs):
        row = dict(attrs)
        assert tag not in ("script", "iframe")
        if "id" in row:
            assert row["id"] not in self.ids
            self.ids.add(row["id"])
        if "href" in row:
            self.refs.append(row["href"])

data = json.loads(Path("system.json").read_bytes())
mode = json.load(sys.stdin)["id"]
assert data["schema"] == 1
if mode in ("contrast", "final"):
    assert ds.validate(data) == 32
    broken = copy.deepcopy(data)
    broken["tokens"]["dark"]["ink"] = broken["tokens"]["dark"]["canvas"]
    try:
        ds.validate(broken)
    except ValueError:
        pass
    else:
        raise AssertionError("Missed contrast regression")
if mode in ("components", "final"):
    for component in data["components"]:
        broken = copy.deepcopy(data)
        broken["components"].remove(component)
        broken["patterns"][0]["components"] = [component["id"]]
        try:
            ds.validate(broken)
        except ValueError:
            continue
        raise AssertionError("Dangling component")
if mode in ("pages", "final"):
    pages = {}
    for role in ds.AUDIENCES:
        page = Links()
        page.feed(ds._render(ds._escaped(data), role))
        page.close()
        pages[role + ".html"] = page
    for name, page in pages.items():
        for ref in page.refs:
            filename, _, anchor = ref.partition("#")
            dest = pages[filename or name]
            assert not anchor or anchor in dest.ids
print(json.dumps(dict(passed=3 if mode == "final" else 1, failed=0, skipped=0)))
'''


def run(root, *args):
    p = subprocess.run([sys.executable, "-I", "-B", "-X", "utf8", str(CLI), "--root", str(root), *args],
                       cwd=root, check=True, stdout=subprocess.PIPE, timeout=90)
    return json.loads(p.stdout)


def trial(root, case, number, arm):
    root.mkdir()
    names = ["tokens.py", "intake.py", "workspace.py", "profiles.py", "design_system.py"]
    for name in names:
        shutil.copyfile(HOME / "scripts" / name, root / name)
    shutil.copyfile(HOME / "examples/system.json", root / "system.json")
    (root / "checks.py").write_bytes(CHECK.encode())
    run(root, "init", "--goal", "Verify an offline design guide")
    path = root / ".loom/project.json"
    cfg = json.loads(path.read_bytes())
    checks = ["contrast", "components", "pages"]
    argv = ["{python}", "-I", "-B", "-S", "checks.py"]
    cfg["checks"] = [dict(id="final", argv=argv, covers=run(root, "plan")["obligations"])]
    fast = arm == "loomix"
    cfg["preflight"] = dict(
        always=["schema"], required=[], workers=3 if fast else 1, reuse=fast,
        adapters=[dict(id=name, argv=argv) for name in ["schema", *checks]],
        areas=[dict(id="guide", paths=["system.json"], depends=[], tests=checks)],
        isolated={name: [*names, "checks.py", "system.json"] for name in checks})
    path.write_bytes(json.dumps(cfg).encode())
    run(root, "preflight", "--snapshot", "--trust", run(root, "plan")["candidate"])
    run(root, "performance", "start", "--arm", arm, "--case", str(case), "--trial", str(number),
        "--model", "1", "--environment", "1", "--checks", "1", "--budget", "1")
    page = root / "system.json"
    data = json.loads(page.read_bytes())
    field = ("access", "avoid", "use")[(case - 1) // 4]
    data["components"][(case - 1) % 4][field] += " Review the offline state."
    page.write_bytes(json.dumps(data).encode())
    key = run(root, "plan")["candidate"]
    run(root, "performance", "phase", "preflight")
    first = run(root, "preflight", "--trust", key, "--reason", "first")
    repeat = run(root, "preflight", "--trust", key, "--reason", "review")
    assert first["checks"] == repeat["checks"] and not first.get("reused")
    assert set(repeat.get("reused", [])) == (set(checks) if fast else set())
    run(root, "performance", "phase", "qualification")
    full = run(root, "qualify", "--trust", key)
    assert full["checks"]["final"]["passed"] == 3 and "reused" not in full
    run(root, "seal")
    assert run(root, "verify")["run"] == full["run"]
    run(root, "performance", "finish", "--outcome", "passed", "--defects", "0",
        "--regressions", "0", "--rework", "0", "--tokens", "0", "--cost-micros", "0")
    return run(root, "performance", "export", "--arm", arm)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--cases", type=int, choices=range(1, 13), default=12)
    parser.add_argument("--trials", type=int, choices=range(1, 9), default=1)
    args = parser.parse_args()
    if not __debug__:
        parser.error("Run without optimization")
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        rows = {}
        for case in range(1, args.cases + 1):
            for number in range(1, args.trials + 1):
                arms = ("baseline", "loomix")
                for arm in (arms if (case + number) % 2 == 0 else reversed(arms)):
                    result = trial(root / f"{case}-{number}-{arm}", case, number, arm)
                    if arm in rows:
                        rows[arm]["trials"].extend(result["trials"])
                    else:
                        rows[arm] = result
        for arm, report in rows.items():
            (root / (arm + ".json")).write_bytes(json.dumps(report).encode())
        print(json.dumps(run(root, "performance", "compare", "baseline.json", "loomix.json"), indent=2))


if __name__ == "__main__":
    main()
