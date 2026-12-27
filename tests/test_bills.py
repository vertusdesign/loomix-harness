"""Offline monetary arithmetic and hostile inputs."""

import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / "scripts"))
import bills


class Bills(unittest.TestCase):
    def setUp(self):
        self.fixture = json.loads((BASE / "examples/bills.json").read_bytes())

    def test_boundaries_and_prepaid_exit(self):
        data = bills.compare(self.fixture)
        self.assertEqual(data["currency"], "USD")
        rows = {(r["scenario"], r["plan"]): r for r in data["rows"]}
        self.assertEqual(len(rows), 10)
        self.assertEqual([rows[k, "monthly"]["total"] for k in ("low", "limit", "first-extra")],
                         ["1200", "1200", "1205"])
        self.assertEqual(rows["early-exit", "annual"]["paid_months"], 12)
        self.assertEqual(rows["early-exit", "annual"]["total"], "12100")
        self.assertEqual(rows["early-exit", "monthly"]["total"], "3700")
        self.assertEqual(rows["year", "monthly"]["total"], "14400")
        self.assertEqual(rows["year", "annual"]["total"], "12000")

    def test_renewal_and_large_values_are_exact(self):
        plan = self.fixture["plans"][1]
        plan.update(fee=0, extra=10**9, included=0)
        self.fixture["scenarios"] = [{"id": "high", "usage": [10**9] * 13}]
        annual = bills.compare(self.fixture)["rows"][1]
        self.assertEqual(annual["paid_months"], 24)
        self.assertEqual(annual["total"], "13000000000000000000")

    def test_reject_invalid_or_unmodelled_contracts(self):
        for key, value in [("fee", -1), ("extra", 1.1), ("term_months", True),
                           ("included", False), ("term_months", 3), ("id", "annual"),
                           ("included", 10**9 + 1), ("id", "../private"), ("rollover", True)]:
            case = copy.deepcopy(self.fixture)
            case["plans"][0][key] = value
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                bills.compare(case)
        for usage in [[], [True], [None], [0] * 61, [-2], [3.5], "5"]:
            self.fixture["scenarios"][0]["usage"] = usage
            with self.assertRaises(ValueError):
                bills.compare(self.fixture)

    def test_bad_local_input_is_private(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d).resolve()
            for payload in ('{"currency":"PRIVATE","currency":"USD"}', 'PRIVATE', 'x' * 65537):
                (root / "bad.json").write_bytes(payload.encode())
                p = subprocess.run(
                    [sys.executable, "-I", "-B", str(BASE / "scripts/loomix.py"), "--root",
                     d, "bills", "--input", "bad.json"], capture_output=True, timeout=10, cwd=d)
                self.assertEqual(p.returncode, 2)
                self.assertNotIn(b"PRIVATE", p.stdout + p.stderr)
                self.assertNotIn(b"Traceback", p.stderr)
                self.assertEqual(list(root.iterdir()), [root / "bad.json"])
