"""Disposable native adapter. It can only check the shipped examples, never a real project."""
import argparse
from hashlib import sha256
import json
from math import ceil
from pathlib import Path
import platform
from statistics import median
import subprocess
import sys
import tempfile
import time

KIT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(KIT / "scripts"))
from dependency_graph import deployment, fingerprint
from incremental import Engine
from workspace import checksum, digest, need

INPUTS = {
    "retention": ("retention.csv", "--axis seconds --unit percent --duration 60"),
    "timeline": ("chapters.txt", "--duration 60"),
    "outliers": ("outliers.json", ""),
    "model-trials": ("trials.json", ""),
    "capacity": ("capacity.json", ""),
    "assurance": ("assurance.json", ""),
    "bills": ("bills.json", ""),
    "bulk": ("bulk.json", ""),
    "system": ("system.json", "--output guide.html"),
}
CASES = {name: [name + ".valid"] for name in (*INPUTS, "guide", "permission", "integration")}
CASES["module"] = ["test_empty_title", "test_foreground", "test_title"]
CARD = KIT / "tutorial/precision"
RUN_TESTS = """
import json, pathlib, sys, unittest
sys.path.insert(0, str(pathlib.Path.cwd()))
import test_card
names = unittest.defaultTestLoader.getTestCaseNames(test_card.Card)
suite = unittest.defaultTestLoader.loadTestsFromTestCase(test_card.Card)
result = unittest.TestResult()
suite.run(result)
if result.wasSuccessful() and not result.skipped and not result.expectedFailures and result.testsRun == len(names):
    print(json.dumps(names))
"""


def experiment(home, pairs):
    root = home / "fixture"
    root.mkdir()
    source = {name: (KIT / "examples" / item[0]).read_bytes() for name, item in INPUTS.items()}
    source.update(guide=b"Verify the destination.", permission=b"<!-- loomix-deployment scope=demo.install allowed=false -->")
    source["module"] = (CARD / "card.py").read_bytes()
    suite = (CARD / "tests/test_card.py").read_bytes()
    policy = digest([checksum(Path(__file__)), sha256(suite).hexdigest()])
    runtime = dict(python=platform.python_version(), platform=sys.platform,
                   kit=digest({p.name: checksum(p) for p in (KIT / "scripts").glob("*.py")}))
    base = "first"
    values = source.copy()

    def snapshot():
        nodes = deployment("AGENTS.md", values["permission"].decode())
        nodes["test"] = dict(kind="test", digest=policy, depends=[])
        groups = {}
        for name, content in values.items():
            if name == "permission":
                deps = ["AGENTS.md#permission", "AGENTS.md#rules"]
            else:
                nodes[name] = dict(kind="file", digest=sha256(content).hexdigest(), depends=[])
                if name == "guide":
                    nodes[name].update(kind="document", role="editorial", path="guide.md")
                deps = [name]
            groups[name] = dict(tests=CASES[name], depends=["test", *deps], kind="check",
                                fresh=False, isolated=True)
        groups["integration"] = dict(tests=CASES["integration"], depends=sorted(nodes),
                                     kind="check", fresh=True, isolated=False)
        graph = dict(schema=1, nodes=nodes, units=groups)
        return dict(candidate=digest([base, nodes]), base=base, graph=graph, inventory=CASES,
                    policy=policy, environment=runtime)

    def execute(name):
        if name == "module":
            with tempfile.TemporaryDirectory(dir=root) as worker:
                (Path(worker) / "card.py").write_bytes(values[name])
                (Path(worker) / "test_card.py").write_bytes(suite)
                result = subprocess.run([sys.executable, "-I", "-B", "-S", "-X", "utf8", "-c", RUN_TESTS],
                                        cwd=worker, capture_output=True, timeout=30)
                ok = result.returncode == 0 and result.stdout and json.loads(result.stdout) == CASES[name]
        elif name == "guide":
            ok = b"destination" in values[name]
        elif name == "permission":
            ok = bool(deployment("AGENTS.md", values[name].decode()))
        elif name == "integration":
            ok = set(values) == set(source) and all(values.values())
        else:
            path, flags = INPUTS[name]
            with tempfile.TemporaryDirectory(dir=root) as worker:
                (Path(worker) / path).write_bytes(values[name])
                result = subprocess.run([sys.executable, "-I", "-B", "-S", "-X", "utf8",
                                         str(KIT / "scripts/loomix.py"), name, "--input", path, *flags.split()],
                                        cwd=worker, capture_output=True, timeout=30)
                ok = result.returncode == 0 and isinstance(json.loads(result.stdout), dict)
        return dict(cases=[[case, "passed" if ok else "failed"] for case in CASES[name]], complete=True, unstable=False)

    # Trusted constants here are only for this disposable demonstration.
    adapter = Engine(root, home / "controller", "demo", snapshot, pin=fingerprint(snapshot()["graph"]),
                     review=digest("fixture-only"), period=50, sample=100000,
                     limits=dict(short=["guide", "permission"], ram_mib_per_worker=128,
                                 disk_mib_per_worker=16, wait_seconds=60))
    for attempt in ("seed", "control"):
        result = adapter.run(attempt, execute)
        need(result["complete"], "Failed demonstration checks " + str(result["failed"]))
        adapter.accept(result, lambda packet: packet["complete"] and set(packet["objects"]) == set(CASES))

    def stats(samples):
        return {key: [round(median(row[key] for row in samples), 4),
                      round(sorted(row[key] for row in samples)[ceil(0.95 * pairs) - 1], 4)]
                for key in samples[0]}

    measurements = {}
    for task, edit in {
        "editorial": {"guide": b"Check the destination."},
        "deployment": {"permission": source["permission"].replace(b"false", b"true")},
        "ui-token": {"system": source["system"].replace(b"#19233D", b"#19233C")},
        "font-color": {"module": source["module"].replace(b"#142230", b"#004080")},
        "local-module": {"module": source["module"].replace(b"text.strip()", b"text.lstrip().rstrip()")},
        "new-base": {},
    }.items():
        base, values = task, {**source, **edit}
        need(all(source[k] != values[k] for k in edit), "Example inputs changed")
        samples = {"full": [], "enabled": []}
        for pair in range(pairs):
            for mode in (["full", "enabled"] if pair % 2 == 0 else ["enabled", "full"]):
                began, cpu = time.monotonic(), time.process_time()
                report = adapter.run(f"{task}-{pair}-{mode}", execute, mode)
                need(report["complete"] and adapter.verify(report), "Incomplete demonstration")
                samples[mode].append(dict(seconds=time.monotonic() - began, first=report["seconds"]["first_diagnostic"],
                                          parent_cpu=time.process_time() - cpu, inherited=report["counts"]["inherited"]))
        measurements[task] = {mode: stats(rows) for mode, rows in samples.items()}
    values["module"] = source["module"].replace(b"text.strip()", b"text")
    for mode in ("enabled", "full"):
        report = adapter.run("module-fault-" + mode, execute, mode)
        need(report["failed"] == ["module"], "Expected a missing trim")
    values["module"] = source["module"]
    values["timeline"] = b"00:00 Start\n00:10 End"
    for mode in ("enabled", "full"):
        report = adapter.run("fault-" + mode, execute, mode)
        need(report["failed"] == ["timeline"], "Expected an invalid chapter list")
    return dict(pairs=pairs, admission=False, required=len(CASES), columns=["p50", "p95"],
                detected=True, tasks=measurements)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pairs", type=int, default=1, choices=range(1, 31))
    with tempfile.TemporaryDirectory() as temp:
        print(json.dumps(experiment(Path(temp).resolve(), parser.parse_args().pairs), indent=2))
