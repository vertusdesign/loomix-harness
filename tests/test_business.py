"""Decision checks on synthetic, offline data only."""

from copy import deepcopy
from fractions import Fraction
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import agents
import business
import routing
import workspace


INTENTS = ("business-analysis market-research competitive-analysis financial-analysis marketing-analytics "
           "pricing-analysis business-experiment kpi-design").split()


def sample(name="business"):
    return json.loads((ROOT / "examples" / (name + ".json")).read_bytes())


def metric(result, case, model):
    return result["scenarios"][case]["models"][model]["metrics"]


class Decisions(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name).resolve()
        self.file = self.home / "pilot.json"
        self.file.write_bytes(workspace.raw(sample()))

    def run_cli(self, *args, code=0, kit=ROOT):
        proc = subprocess.run([sys.executable, "-I", "-B", "-X", "utf8", str(kit / "scripts/loomix.py"),
                               "--root", str(self.home), *args], cwd=self.home, capture_output=True, timeout=20)
        self.assertEqual(proc.returncode, code, (proc.stderr, proc.stdout[:200]))
        self.assertNotIn(b"Traceback", proc.stderr)
        self.assertNotIn(b"private-record", proc.stderr)
        if code == 2:
            self.assertFalse(proc.stdout)
        else:
            return json.loads(proc.stdout)

    def test_routes_are_selective(self):
        for name in INTENTS:
            r = self.run_cli("route", name, "--read")
            self.assertEqual(r["mode"], "CONSULT")
            self.assertEqual(r["tools"], [])
            self.assertEqual(r["escalation"]["skill"], "research")
            doc = r["guides"]["business"]
            self.assertEqual(doc.count("\n## "), 1)
            self.assertIn("## " + routing.FOCUSED[name][1], doc)
            self.assertIn("decision memo", doc)
        for name in ("consult", "feature", "pricing", "experiment", "seo-audit", "motion-design"):
            r = self.run_cli("route", name, "--input")
            self.assertNotIn("business", r["use"] + r["tools"])

    def test_composition_and_reuse(self):
        first = self.run_cli("route", "market-research", "--read", "--reuse", "new")
        args = ["route", *INTENTS, "pricing", "experiment", "ux-research", "--input", "--read", "--reuse"]
        r = self.run_cli(*args, first["reuse_key"])
        self.assertEqual(r["guides"]["business"].count("\n## "), 8)
        self.assertIn("Pricing and packaging", r["guides"]["market"])
        self.assertIn("Run a bounded experiment", r["guides"]["decisions"])
        self.assertIn("research", r["guides"])
        self.assertEqual(r["tools"], ["business", "bills", "study"])
        self.assertEqual(self.run_cli(*args, r["reuse_key"])["guides"], {})
        build = self.run_cli("route", *INTENTS, "feature", "ui", "--risk", "permission", "--read")
        self.assertEqual(build["mode"], "FULL")
        self.assertTrue({"business", "security", "engineering", "design-system"} <= set(build["use"]))
        self.assertEqual(list(self.home.iterdir()), [self.file])

    def test_installed_replay(self):
        files = agents._source()[0]
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder).resolve()
            for name in files:
                dest = base / name
                dest.parent.mkdir(exist_ok=True, parents=True)
                dest.write_bytes((ROOT / name).read_bytes())
            self.assertTrue((base / "references/business-models.md").is_file())
            for example in ("business", "market-entry"):
                self.file.write_bytes((base / f"examples/{example}.json").read_bytes())
                replay = self.run_cli("business", "--input", self.file.name, code=1, kit=base)
                self.assertEqual(replay, business.evaluate(sample(example)))
            self.run_cli("route", *INTENTS, "--read", kit=base)

    def test_marketing_finance_and_customer_outcomes(self):
        r = self.run_cli("business", "--input", self.file.name, code=1)
        self.assertFalse(r["authorizes_action"])
        for name, romi, triage in (("base", "-0.4", "revise"), ("upside", "0.2", "review"),
                                   ("delayed", "0.2", "revise"), ("unmeasured", None, "investigate")):
            x = metric(r, name, "campaign")
            self.assertEqual((x["roas"], x["romi"], x["break_even_incremental_sales"]), ("5", romi, "333334"))
            self.assertEqual(r["scenarios"][name]["triage"], triage)
        self.assertEqual(metric(r, "hold", "cash")["npv"], "0")
        x = metric(r, "delayed", "operating")
        self.assertEqual((x["gross_margin"], x["contribution_rate"], x["operating_profit"]), ("0.4", "0.3", "20000"))
        self.assertEqual((x["working_capital"], x["current_ratio"], x["break_even_units"]), ("120000", "5", "34"))
        c = metric(r, "delayed", "cash")
        self.assertEqual((c["closing_cash"], c["low_cash"], c["funding_gap"]), ("150000", "-10000", "20000"))
        self.assertGreater(float(c["npv"]), 0)
        self.assertEqual(c["first_breach_month"], "1")
        self.assertEqual(self.file.read_bytes(), workspace.raw(sample()))

    def test_experiment_does_not_approve_rollout(self):
        spec = sample()
        trial = spec["scenarios"][1]["models"]["experiment"]["inputs"]
        e = metric(business.evaluate(spec), "base", "experiment")
        self.assertEqual((e["difference"], e["relative_lift"], e["threshold_gap"]), ("0.02", "0.2", "0.005"))
        trial.update(harm=True, complete=False, randomized=False, control_wins=0, treated_wins=1)
        r = business.evaluate(spec)
        self.assertIsNone(metric(r, "base", "experiment")["relative_lift"])
        self.assertEqual(r["scenarios"]["base"]["triage"], "stop")
        self.assertTrue({"window-open", "observational-only", "below-practical-threshold"}
                        <= set(r["scenarios"]["base"]["findings"]))

    def test_cohort_maturity_and_mix(self):
        r = business.evaluate(sample())
        a = metric(r, "cohort", "acquisition")
        self.assertEqual((a["cac"], a["discounted_cac_payback_month"], a["payback_uses_forecast"]), ("5000", "3", True))
        self.assertEqual((a["observed_pv_per_customer"], a["projected_ltv"]), ("3450.64209391", "6352.80273425"))
        s = metric(r, "cohort", "recurring")
        self.assertEqual((s["mrr"], s["arr"], s["nrr"], s["grr"], s["customer_churn"]),
                         ("135000", "1620000", "1.05", "0.85", "0.1"))
        d = metric(r, "cohort", "diagnostics")
        self.assertEqual((d["difference"], d["within"], d["mix"]), ("-0.19", "0.05", "-0.24"))
        self.assertIn("mix-reverses-direction", r["scenarios"]["cohort"]["findings"])

    def test_no_invented_lifetime_or_cac(self):
        x = dict(acquisition_cost=100, new_customers=0, monthly_bps=0, observed=[], forecast=[])
        issues = []
        a = business.acquisition(x, issues)
        self.assertIsNone(a["cac"])
        self.assertIn("no-new-customers", issues)
        x.update(new_customers=1, observed=[90, -50, 0])
        a = business.acquisition(x, [])
        self.assertIsNone(a["projected_ltv"])
        self.assertIsNone(a["discounted_cac_payback_month"])
        self.assertEqual(a["observed_pv_per_customer"], 40)
        x.update(forecast=[0, 0])
        self.assertEqual(business.acquisition(x, [])["projected_ltv"], 40)

    def test_market_and_pricing(self):
        spec = sample("market-entry")
        r = business.evaluate(spec)
        self.assertIsNone(metric(r, "overlap", "market")["tam"])
        m = metric(r, "deduplicated", "market")
        self.assertEqual((m["tam"], m["sam"], m["som"], m["top_down_gap"]),
                         ("24000000", "12000000", "360000", "-1000000"))
        self.assertEqual((m["allocation"], m["demand_fraction_served"]), ("proportional-to-expected-wins", "0.5"))
        self.assertEqual([m["segments"][k]["allocated_wins"] for k in ("studio", "agency")], ["20", "5"])
        options = metric(r, "deduplicated", "alternatives")
        self.assertIsNone(options["bundle"]["year_one"])
        self.assertIn("bundle-unverified-fit", r["scenarios"]["deduplicated"]["findings"])
        p = metric(r, "deduplicated", "pricing")
        self.assertEqual((p["arc_elasticity"], p["match_units"], p["contribution_change"]),
                         ("-1.28571429", "70", "50000"))
        data = spec["scenarios"][1]["models"]["market"]["inputs"]
        data["capacity"] = 0
        self.assertEqual(business.market(data, [])["som"], 0)
        data["segments"][1]["id"] = "studio"
        with self.assertRaises(ValueError):
            business.evaluate(spec)

    def test_capital_and_ambiguous_irr(self):
        def calc(flows):
            return business.cash(dict(opening=100, reserve=0, monthly_bps=1000, flows=flows), [])
        self.assertEqual(calc([-100, 110])["npv"], 0)
        self.assertEqual(business.render(calc([-100, 110])["monthly_irr"]), "0.1")
        self.assertIsNone(calc([-100, 105])["discounted_payback_month"])
        self.assertIsNone(calc([-100, 230, -132])["monthly_irr"])
        self.assertEqual(calc([0, -10, -30])["runway_months"], 5)
        self.assertIsNone(calc([0, 0])["runway_months"])
        self.assertEqual(business.present([-100, 20, 100], Fraction(1, 10)), Fraction(100, 121))

    def test_reversal_and_missing_denominators(self):
        issues = []
        x = business.cash(dict(opening=10, reserve=0, monthly_bps=0, flows=[-5, 5, -10, 10]), issues)
        self.assertEqual((x["payback_month"], x["discounted_payback_month"]), (3, 3))
        self.assertIn("payback-reversed", issues)
        x = business.acquisition(dict(acquisition_cost=1, new_customers=1, monthly_bps=0,
                                      observed=[1, -1], forecast=[1]), issues)
        self.assertEqual((x["discounted_cac_payback_month"], x["payback_uses_forecast"]), (3, True))
        self.assertIn("cac-payback-reversed", issues)
        business.campaign(dict(ads=0, marketing=10, attributed=500, incremental=40, contribution_bps=5000), issues)
        self.assertIn("no-ad-cost-base", issues)
        with self.assertRaises(ValueError):
            business.recurring(dict(opening_mrr=100, lost=1, contraction=99, expansion=0, new_mrr=0,
                                    opening_customers=1, churned=1, added=0), [])

    def test_no_positive_margin(self):
        inputs = dict(units=2, price=100, unit_cogs=50, unit_other_variable=10, fixed=101,
                      current_assets=0, current_liabilities=0)
        self.assertEqual(business.operating(inputs, [])["break_even_units"], 3)
        for cogs in (90, 110):
            inputs["unit_cogs"] = cogs
            self.assertIsNone(business.operating(inputs, [])["break_even_units"])
        issues = []
        x = business.campaign(dict(ads=1, marketing=1, attributed=1000, incremental=100, contribution_bps=-500), issues)
        self.assertEqual(x["romi"], -6)
        self.assertIsNone(x["break_even_incremental_sales"])

    def test_valid_single_model(self):
        s = sample()
        s["scenarios"] = s["scenarios"][2:3]
        self.file.write_bytes(workspace.raw(s))
        r = self.run_cli("business", "--input", self.file.name)
        self.assertEqual(r["attention"], [])
        self.assertEqual(r["sources"]["demo"]["basis"], "synthetic")

    def test_invalid_or_private_inputs(self):
        for doc in (b'{"private-record":0,"private-record":1}', b'x' * 131073, b'[]', b'\xff',
                    self.file.read_bytes().replace(b'100000', b'1e999', 1)):
            self.file.write_bytes(doc)
            self.run_cli("business", "--input", self.file.name, code=2)
        self.run_cli("business", "--input", "../private-record", code=2)

    def test_strict_contract(self):
        source = sample()
        for v in (True, -1, None, "", 10**12 + 1, 1.25, float("inf")):
            s = deepcopy(source)
            s["scenarios"][0]["models"]["cash"]["inputs"]["opening"] = v
            with self.assertRaises(ValueError):
                business.evaluate(s)
        for replacement in (dict(currency="usd"), dict(scenarios=[]), dict(sources={}), dict(extra=0),
                            dict(scenarios=[source["scenarios"][0]] * 2), dict(period="secret path")):
            with self.assertRaises(ValueError):
                business.evaluate(dict(source, **replacement))
        for key, field, value in (("campaign", "ads", 100001), ("cash", "flows", [1] * 62),
                                  ("experiment", "treated_wins", 1001), ("campaign", "contribution_bps", -10001)):
            s = deepcopy(source)
            s["scenarios"][1]["models"][key]["inputs"][field] = value
            with self.assertRaises(ValueError):
                business.evaluate(s)
