"""Paired native experiment on two private, flat exports of unchanged JS files.

Use an absolute trusted Node path. Only syntax is checked. Every input is
read once into an immutable byte string before the measured portion.
"""

import argparse
from hashlib import sha256
import json
from math import ceil
import os
from pathlib import Path
import platform
import re
from statistics import median
import subprocess
import sys
from tempfile import TemporaryDirectory
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from dependency_graph import fingerprint
from incremental import Engine
from workspace import digest, need


def child_usage(worker):
    """Optional measurements for the Windows historical control, after child exit."""
    if sys.platform != "win32":
        return None, None
    import ctypes as ct

    class Memory(ct.Structure):
        _fields_ = [("size", ct.c_ulong), ("faults", ct.c_ulong),
                    ("peak", ct.c_size_t), ("rest", ct.c_size_t * 7)]

    handle = ct.c_void_p(int(worker._handle))
    times = [ct.c_ulonglong() for _ in range(4)]
    memory = Memory()
    memory.size = ct.sizeof(memory)
    cpu = peak = None
    if ct.windll.kernel32.GetProcessTimes(handle, *(ct.byref(t) for t in times)):
        cpu = (times[2].value + times[3].value) / 1e7
    if ct.windll.psapi.GetProcessMemoryInfo(handle, ct.byref(memory), memory.size) and memory.peak:
        peak = memory.peak / 2**20
    return cpu, peak


def inputs(root):
    need(root.is_dir() and root.absolute() == root.resolve(), "Use plain local exports")
    files = sorted(root.iterdir())
    need(3 <= len(files) <= 51 and all(p.is_file() and p.absolute() == p.resolve()
                                       and p.stat().st_nlink == 1 and p.stat().st_size <= 2_000_000
                                       for p in files), "Supply REVISION and 2 to 50 small scripts")
    revision = (root / "REVISION").read_text("ascii").strip()
    scripts = {p.name: p.read_bytes() for p in files if p.suffix == ".js"}
    need(len(scripts) + 1 == len(files) and re.fullmatch("[a-f0-9]{40}|[a-f0-9]{64}", revision),
         "Use revision and plain JS files only")
    return revision, scripts


def measured(root, binary, before, after, count):
    need(binary.is_absolute() and binary.is_file() and binary.suffix.lower() not in (".cmd", ".bat"),
         "Use an absolute Node executable")
    need(before[0] != after[0] and before[1] == after[1], "Use two revisions with identical scripts")
    child_env = {"SystemRoot": os.environ["SystemRoot"]} if os.name == "nt" else {}
    sandbox = root / "empty"
    sandbox.mkdir()
    args = [str(binary), "--input-type=commonjs", "--check"]
    stamp = binary.stat()
    with binary.open("rb") as stream:
        node_hash = sha256()
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            node_hash.update(chunk)
    version = subprocess.check_output([str(binary), "--version"], cwd=sandbox,
                                      env=child_env, timeout=10).decode("ascii").strip()
    environment = dict(node=node_hash.hexdigest(), platform=platform.platform(), python=sys.version)
    policy = digest([args, child_env, sha256(Path(__file__).read_bytes()).hexdigest()])
    units = {f"js-{i:03}": key for i, key in enumerate(before[1])}
    inventory = {name: [name + ".syntax"] for name in units}
    first, last = list(units)[0], list(units)[-1]
    revision, scripts = before
    readings = []

    def snapshot():
        now = binary.stat()
        need((stamp.st_size, stamp.st_mtime_ns) == (now.st_size, now.st_mtime_ns), "Runtime changed")
        nodes = {"parser": dict(kind="test", digest=policy, depends=[])}
        groups = {}
        for name, key in units.items():
            nodes[key] = dict(kind="file", digest=sha256(scripts[key]).hexdigest(), depends=[])
            groups[name] = dict(kind="check", tests=inventory[name], fresh=name == first,
                                isolated=True, depends=["parser", key])
        graph = dict(schema=1, nodes=nodes, units=groups)
        return dict(candidate=digest([revision, nodes]), base=revision, graph=graph,
                    inventory=inventory, environment=environment, policy=policy)

    def execute(name):
        with subprocess.Popen(args, cwd=sandbox, env=child_env, stdin=subprocess.PIPE,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) as child:
            try:
                child.communicate(scripts[units[name]], timeout=10)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()
                raise
            readings.append(child_usage(child))
            need(child.returncode in (0, 1), "Parser unavailable")
            status = "failed" if child.returncode else "passed"
            return dict(cases=[[inventory[name][0], status]], complete=True, unstable=False)

    # This is a disposable simulation. Nothing here can approve an external project.
    engine = Engine(sandbox, root / "control", "syntax-experiment", snapshot,
                    pin=fingerprint(snapshot()["graph"]), review=digest("fixture-only"), period=50,
                    sample=100_000, limits=dict(ram_mib_per_worker=128, disk_mib_per_worker=8,
                                                wait_seconds=60))
    for step in ("baseline", "calibration"):
        report = engine.run(step, execute, "shadow")
        need(report["counts"]["executed"] == len(units) and not report["misses"], "Shadow mismatch")
        engine.accept(report, lambda r: r["complete"] and r["counts"]["required"] == len(units))

    revision, scripts = after
    results = dict(full=[], enabled=[])
    for pair in range(count):
        for mode in (["full", "enabled"] if pair % 2 == 0 else ["enabled", "full"]):
            readings.clear()
            start, cpu = time.perf_counter(), time.process_time()
            report = engine.run(f"experiment-{pair}-{mode}", execute, mode)
            need(engine.verify(report), "Unconfirmed result")
            elapsed, parent = time.perf_counter() - start, time.process_time() - cpu
            times = report["seconds"]
            need(not report["misses"] and report["counts"]["required"] == len(units), "Lost coverage")
            row = dict(elapsed_s=elapsed, first_s=times["first_diagnostic"], parent_cpu_s=parent,
                       executed=report["counts"]["executed"], inherited=report["counts"]["inherited"],
                       wait_s=times["resources"] + times["queue"])
            if readings and all(c is not None and m is not None for c, m in readings):
                row.update(child_cpu_s=sum(c for c, _ in readings), child_peak_mib=max(m for _, m in readings))
            results[mode].append(row)

    # Mutate the last eligible copy only. Missing this defect invalidates the experiment.
    scripts = dict(scripts)
    scripts[units[last]] = b"const broken = ;\n" + scripts[units[last]]
    for mode in ("enabled", "full"):
        report = engine.run("defect-" + mode, execute, mode)
        need(not report["complete"] and report["failed"] == [last], "Syntax defect missed")

    def stats(rows, key):
        values = sorted(r[key] for r in rows)
        return dict(p50=round(median(values), 4), p95=round(values[ceil(.95 * len(values)) - 1], 4))

    summary = {mode: {k: stats(rows, k) for k in set.intersection(*(set(r) for r in rows))}
               for mode, rows in results.items()}
    return dict(pairs=count, scripts=len(units), node=version, python=platform.python_version(),
                defect_detected=True, admission=False, **summary)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    parser.add_argument("--node", required=True, type=Path)
    parser.add_argument("--pairs", type=int, default=10)
    flags = parser.parse_args()
    need(1 <= flags.pairs <= 100, "Use one to 100 pairs")
    with TemporaryDirectory() as work:
        print(json.dumps(measured(Path(work).resolve(), flags.node, inputs(flags.before),
                                  inputs(flags.after), flags.pairs), sort_keys=True, indent=2))
