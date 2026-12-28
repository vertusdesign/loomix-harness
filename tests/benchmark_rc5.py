"""Compare two trusted source kits on identical, disposable Git fixtures. No native build."""

from contextlib import ExitStack
import json
import math
import os
from pathlib import Path
import statistics
import subprocess
import sys
from time import perf_counter
from unittest.mock import patch


def serve(kit, size):
    sys.path.insert(0, str(kit / "tests"))
    import test_lite
    import lite
    import workspace

    class Project(test_lite.Local):
        def file(self, path, text):
            if path == "scripts/check.py":
                for i in range(size):
                    super().file(f"Resources/content/item-{i}.txt", "Label\n" * 100)
            return super().file(path, text)

    task = Project()
    try:
        task.setUp()
        task.ui.write_bytes(b'Text("New title")')
        commits = 0
        for line in sys.stdin:
            target = int(line)
            while commits < target:
                commits += 1
                task.ui.write_bytes(f'Text("New title {commits}")'.encode())
                task.git("commit", "-qam", "Iteration " + str(commits))
            with patch.object(lite, "git", wraps=lite.git) as git, \
                    patch.object(workspace, "inventory", wraps=workspace.inventory) as inv, \
                    patch.object(workspace, "engine", wraps=workspace.engine) as engine:
                start = perf_counter()
                item = task.cli("lite")
                first = perf_counter()
                task.assertEqual(item["tier"], "lite")
                run = task.run_local(item)
                task.assertEqual(task.cli("lite", "--gate")["status"], "passed")
                end = perf_counter()
                task.assertEqual(run["status"], "passed")
                task.assertEqual(len(run["completed"]), 2)
                print(json.dumps(dict(seconds=end-start, preview=first-start, checks=item["checks"],
                                      git=git.call_count, inventories=inv.call_count, engines=engine.call_count,
                                      commits=target, extra_files=size, version=workspace.VERSION)), flush=True)
    finally:
        task.doCleanups()


def compare(previous, repeats, extra):
    with ExitStack() as stack:
        workers = []
        for kit in (previous, Path(__file__).resolve().parents[1]):
            workers.append(stack.enter_context(subprocess.Popen(
                [sys.executable, "-I", "-B", "-X", "utf8", __file__, "--measure", kit, str(extra)],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, env=dict(os.environ))))
        for commits in (0, 32):
            records = [[], []]
            for iteration in range(repeats):
                for i in (iteration % 2, 1 - iteration % 2):
                    worker = workers[i]
                    worker.stdin.write(str(commits) + "\n")
                    worker.stdin.flush()
                    row = json.loads(worker.stdout.readline())
                    records[i].append(row)
                    print(json.dumps(row), flush=True)
                if records[0][-1]["checks"] != records[1][-1]["checks"]:
                    raise ValueError("Different checks")
            for batch in records:
                values = sorted(row["seconds"] for row in batch)
                print(json.dumps(dict(summary=batch[0]["version"], commits=commits, samples=repeats,
                                      p50=statistics.median(values), p95=values[math.ceil(.95 * repeats)-1],
                                      preview_p50=statistics.median(row["preview"] for row in batch))), flush=True)
        for worker in workers:
            worker.stdin.close()
            if worker.wait(timeout=30):
                raise ValueError("Fixture failed to close")


if __name__ == "__main__":
    if sys.argv[1:2] == ["--measure"]:
        serve(Path(sys.argv[2]).resolve(), int(sys.argv[3]))
    elif len(sys.argv) == 4 and 1 <= int(sys.argv[2]) <= 100 and 0 <= int(sys.argv[3]) <= 5000:
        compare(Path(sys.argv[1]).resolve(strict=True), int(sys.argv[2]), int(sys.argv[3]))
    else:
        raise SystemExit("Supply a trusted RC4 source folder, pair count and extra file count")
