"""A cold archive is historical evidence only, even when every receipt agrees."""

import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "tutorial" / "ltk_shadow.py"
SPEC = importlib.util.spec_from_file_location("ltk_shadow", SCRIPT)
observer = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(observer)


def write(folder, name, body):
    data = json.dumps(body, sort_keys=True).encode()
    (folder / (name + ".json")).write_bytes(data)
    return hashlib.sha256(data).hexdigest()


def save(root, tag, defect=None):
    folder = root / "tmp" / "acceptance"
    folder.mkdir(parents=True, exist_ok=True)
    digest = observer.digest
    group = ["core", ["alpha"]]
    stamp = dict(candidate=digest(tag), sources=digest([tag]), base="base", head=tag,
                 builds=dict(desktop="a", checkout="b"), environment="env", grouping=digest([group]),
                 loomix_candidate=tag, loomix_freeze=tag, policy=2, ticket=tag)
    write(folder, "attempt", dict(stamp=stamp, attempt=tag, finished=True))
    hashes, counts = {}, {}
    events = [dict(unit="prepare", at=100, seconds=2, status="pass"),
              dict(unit="queue", at=100, seconds=0, status="acquired")]
    for stage in observer.STAGES:
        row = dict(stamp, stage=stage, attempt=tag, passed=True, tier="critical", seconds=1, count=1)
        if stage in ("web", "node"):
            row.update(checks=["case"])
        if stage in ("zip", "documents"):
            row.update(docs=1, links=2)
        if stage == "python":
            group_name = digest([0, *group])
            row.update(skipped=0, units=[dict(origin=tag, name=group_name, count=1)],
                       modules=group[1], unit_cache=digest([]), inherited_batches=0,
                       resumed_batches=0, executed_batches=1)
            child = dict(attempt=tag, origin=tag, index=0, group=group[0], modules=group[1], count=1, passed=True)
            write(folder, "python-000", dict(child, checksum=digest(child)))
            events.append(dict(unit="python-000", at=106, seconds=0.8, status="pass"))
        if stage == "mutations":
            row.update(detected=1, checks=[dict(id="mutant", status="detected",
                                                baseline=dict(status="pass"), mutant=dict(status="assertion"))])
        if defect:
            defect(stage, row)
        counts[stage] = row["count"]
        hashes[stage] = write(folder, stage, dict(row, checksum=digest(row)))
        events.append(dict(unit=stage, at=100 + len(hashes), seconds=1, status="pass"))
    write(folder, "events", dict(events=events))
    review = dict(candidate=stamp["candidate"], decision="accept", reports=digest(hashes), sources=stamp["sources"])
    write(folder, "review", review)
    write(root, "ACCEPTED_RUNTIME", dict(stamp["builds"], passed=True, candidate=stamp["candidate"],
                                        review=digest(review), checks=counts, unit_cache=digest([])))


class Observer(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.before, self.after = [Path(temp.name).resolve() / tag for tag in ("left", "right")]
        save(self.before, "A")
        save(self.after, "B")

    def test_aggregate_only_and_no_double_counting(self):
        result = observer.compare(self.before, self.after)
        self.assertFalse(result["admission"])
        self.assertFalse(result["reusable"])
        self.assertTrue(all(result["same"].values()))
        self.assertEqual(result["after"]["window_s"], 9)
        self.assertNotIn("alpha", json.dumps(result))
        with self.assertRaises(ValueError):
            observer.compare(self.before, self.before)

    def test_inconsistent_reports_even_with_matching_checksums(self):
        for target, changes in [("python", dict(skipped=1)), ("web", dict(attempt="A")),
                                ("mutations", dict(detected=0)), ("windows", dict(count=2)),
                                ("python", dict(count=2)), ("node", dict(checks=[])),
                                ("zip", dict(links=1)), ("python", dict(grouping="wrong")),
                                ("python", dict(inherited_batches=1)), ("python", dict(resumed_batches=1))]:
            with self.subTest(target=target, changes=changes):
                save(self.after, "B", lambda stage, row: row.update(changes) if stage == target else None)
                with self.assertRaises(ValueError):
                    observer.compare(self.before, self.after)

    def test_interrupted_or_corrupt_input(self):
        folder = self.after / "tmp" / "acceptance"
        for name in ("events", "python", "python-000", "review", "web"):
            with self.subTest(name=name):
                save(self.after, "B")
                file = folder / (name + ".json")
                if name == "events":
                    write(folder, name, dict(events=[]))
                else:
                    file.write_bytes(b'{"passed": true, "passed": false}')
                with self.assertRaises(ValueError):
                    observer.archive(self.after)

    def test_cli_does_not_print_paths_on_invalid_input(self):
        run = subprocess.run([sys.executable, "-I", "-B", str(SCRIPT), str(self.before), str(self.after / "private")],
                             capture_output=True, timeout=10)
        self.assertEqual(run.returncode, 2)
        self.assertNotIn(b"private", run.stderr)
        self.assertNotIn(b"Traceback", run.stderr)
        self.assertFalse(run.stdout)
