"""Content-bound final check units. A stored unit never grants admission."""

import worker
from pathlib import Path
import time
import precision
import platform
import re
import sys

import admission
import calibration
from delivery import BUDGETS
import flow
import lanes
from preflight import isolated_check, strings
import workspace as ws
from workspace import digest, need

LOCAL = ws.CACHE + "units.json"
FRESH = {"recovery", "mutation", "isolation", "faults", "boundaries", "package",
         "security", "native", "payments", "delivery", "destructive", "migration"}
SENSITIVE = re.compile(
    r"(^|[._/\\-])(agents|claude|polic(y|ies)|contracts?|requirements?|specs?|locks?|"
    r"migrations?|recovery|access|auth|security|secrets?|schema|tests?|checks?|adapters?|"
    r"deployment|packag(e|ing)|workflows?|dependencies|permissions?|fixtures?)([._/\\-]|$)", re.I)


PROTECTED_TEST = re.compile(
    r"(^|_)(helpers?|runners?|shared|common|discovery|conftest|mutation[s]?|faults?|"
    r"isolation|boundaries|boundary|native|setup|teardown|payments?|delivery|destructive|"
    r"release|integration|infrastructure|migrations?|permissions?|schemas?|contracts?)(_|$)")


def names(items, choices):
    return strings(items) and len(set(items)) == len(items) and set(items) <= set(choices)


def validate(cfg, files):
    spec = cfg["admission"]
    need(type(spec) is dict and set(spec) <= {"environment", "areas", "units", "tools", "probes", "required", "heavy", "precision", "isolated_tests"},
         "Invalid admission policy")
    inputs = {n for n in files if not n.startswith(".loom/")}
    early = cfg.get("preflight", {})
    need(names(spec.get("required", []), inputs)
         and names(spec.get("probes", []), [c["id"] for c in early.get("adapters", [])])
         and strings(spec.get("tools", [])) and all(re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._+-]{0,80}", n)
             and not n.lower().endswith((".cmd", ".bat")) for n in spec.get("tools", [])),
         "Declare exact required inputs, tools and readiness adapters")
    need(not set(spec.get("probes", [])) & set(early.get("isolated", {})),
         "Readiness probes require an ordinary early adapter")
    need(names(spec.get("heavy", []), [c["id"] for c in cfg["checks"]])
         and not set(spec.get("heavy", [])) & set(early.get("always", [])),
         "Heavy final adapters must be distinct from early always checks")
    if "precision" in spec:
        need("areas" in spec and "units" in spec, "Precision requires isolated checks")
        precision.validate(cfg, inputs)
    if "isolated_tests" in spec:
        need("units" in spec and "areas" in spec, "Map each isolated test to a unit")
    if not set(spec) & {"areas", "units", "environment"}:
        return
    areas, units = spec.get("areas"), spec.get("units")
    need(type(areas) is dict and areas and type(units) is dict and units
         and flow.string(spec.get("environment")) and len(spec["environment"]) <= 128,
         "Pin a reviewed runtime and nonempty area and unit maps")
    for name, area in areas.items():
        need(re.fullmatch("[a-z0-9_-]{1,64}", name) and type(area) is dict
             and set(area) == {"tier", "files", "depends"} and area["tier"] in BUDGETS
             and names(area["files"], inputs) and area["files"] and names(area["depends"], areas),
             "Check admission area, tier and exact files")
    checks = {c["id"]: c for c in cfg["checks"]}
    blocked = set(early.get("always", [])) | set(cfg.get("resources", {}).get("gui", []))
    blocked.add(cfg.get("reports", {}).get("check"))
    blocked.update(cfg.get("resources", {}).get("browser", []))
    discovered = set()
    builtin = False
    for name, unit in units.items():
        need(name in checks and name not in blocked and type(unit) is dict
             and not FRESH.intersection(checks[name]["covers"])
             and set(unit) == {"areas", "inputs"} and names(unit["areas"], areas) and unit["areas"]
             and names(unit["inputs"], inputs), "Keep protected checks fresh. Declare exact unit dependencies")
        argv = checks[name]["argv"]
        if argv == ["{python}", "-I", "-B", "-S", "{loom}/scripts/adapter.py", "cases"]:
            need(name in spec.get("precision", {}).get("suites", {}), "Declare the unittest inventory")
            builtin = True
            discovered.update(unit["inputs"])
            continue
        need(argv == ["{python}", "-I", "-B", "-S", argv[-1]] and argv[-1] in unit["inputs"]
             and argv[-1].endswith(".py") and not argv[-1].startswith("-") and "{loom}" not in argv[-1],
             "Use a reviewed, isolated Python check with its own declared script")

    # Only reviewed test leaves may vary. Test helpers, adapters and discovery stay protected.
    leaves = spec.get("isolated_tests", [])
    need(names(leaves, inputs), "Declare unique isolated test paths")
    if leaves:
        wanted = set(leaves)
        owner_map = {}
        direct = {a for unit in units.values() for a in unit["areas"]}
        runners = {check["argv"][-1] for check in cfg["checks"]}
        for name, area in areas.items():
            for path in area["files"]:
                if path in wanted:
                    owner_map.setdefault(path, set()).add(name)
    for path in leaves:
        leaf = re.fullmatch(r"tests/test_([a-z][a-z0-9_]{0,95})\.py", path)
        owners = owner_map.get(path, set())
        need(leaf and not SENSITIVE.search(leaf[1]) and not PROTECTED_TEST.search(leaf[1])
             and len(owners) == 1
             and all(areas[n]["tier"] == "module" for n in owners)
             and owners & direct and path not in runners,
             "Keep shared tests, helpers and runners protected")
    if builtin:
        expected = {p for p in inputs if p.startswith("tests/") and
                    (Path(p).match("test*.py") or Path(p).name == "__init__.py")}
        need(expected <= discovered, "Map every discovered unittest file before qualification")


def closure(areas, keys):
    seen, todo = set(), list(keys)
    while todo:
        key = todo.pop()
        if key not in seen:
            seen.add(key)
            todo.extend(areas[key]["depends"])
    return seen


def runtime():
    exe = Path(sys.executable).resolve()
    return [sys.version, sys.platform, platform.machine(), platform.release(), str(exe), ws.checksum(exe)]


def load(root, name):
    path = ws.safe(root, name)
    if path.is_file() and path.stat().st_size <= 32 * 1024**2:
        try:
            data = ws.read(root, name)
            body = data["body"]
            if (data["digest"] == digest(body) and type(body["files"]) is dict
                    and type(body["proofs"]) is dict and body["policy"]):
                return body
        except (ValueError, TypeError, KeyError, RecursionError):
            pass
    return {}


def save(root, name, body):
    ws.save(root, name, dict(body=body, digest=digest(body)))


def shared(root, cfg):
    queue = lanes.Queue(root, cfg["delivery"])
    return queue, "units-" + queue.key + ".json"


def baseline(root, cfg):
    if ws.safe(root, LOCAL).exists():
        data = load(root, LOCAL)
        return data if data.get("checkout") == ws.checkout(root) else {}
    if "delivery" in cfg:
        queue, name = shared(root, cfg)
        with lanes.lock(queue.folder, queue.key):
            data = load(queue.folder, name)
            if data and data.get("seal"):
                return data
    return {}


def publish(root, p, cfg, obj):
    if not cfg["admission"].get("units"):
        return
    body = load(root, LOCAL)
    if body.get("run") != obj["record"]["run"] or body.get("proofs") != obj["record"]["execution"]["proofs"]:
        return  # Damaged or discarded optimization state cannot be propagated.
    if "precision" in cfg["admission"]:
        calibration.verify(root, cfg, obj["record"]["execution"], publish=True)
    body["seal"] = obj["seal"]
    save(root, LOCAL, body)
    if "delivery" in cfg:
        queue, name = shared(root, cfg)
        with lanes.lock(queue.folder, queue.key):
            save(queue.folder, name, body)


def shape(root, path, tier):
    if tier not in ("editorial", "visual"):
        return None
    target = ws.safe(root, path)
    if target.stat().st_size > 1024 * 1024:
        return None
    try:
        if tier == "editorial" and path.lower().endswith((".md", ".txt", ".rst")):
            text = target.read_text(encoding="utf8")
            if not any(mark in text for mark in ("```", "~~~", "<script", ".. code", "``")):
                return "prose"
        if tier == "visual" and path.endswith(".json"):
            data = ws.read(root, path)
            if type(data) is dict and data and all(
                    re.fullmatch(r"(font|color|spacing|size|radius|palette)([._-][a-z0-9_-]+)?", k, re.I)
                    and (type(v) in (int, float) or type(v) is str and
                         re.fullmatch(r"[a-zA-Z0-9# .,_%-]{1,80}", v)) for k, v in data.items()):
                return digest({k: type(v).__name__ for k, v in data.items()})
    except (ValueError, RecursionError):
        pass
    return None


class Plan:
    def __init__(self, root, p, cfg, files, stamp, reason="auto", *, diagnostic=False, forecast=False):
        self.detail = cfg.get("admission", {}).get("precision")
        self.suites = self.detail["suites"] if self.detail else {}
        self.selected = {n: sorted(cases) for n, cases in self.suites.items()}
        self.retained = {n: {} for n in self.suites}
        self.fields, self.edits, self.boundaries = {}, set(), set()
        self.diagnostic = diagnostic
        self.shadow = {}
        self.root, self.p, self.cfg, self.files = root, p, cfg, files
        spec = cfg.get("admission", {})
        self.areas, self.units = spec.get("areas", {}), spec.get("units", {})
        self.inputs, self.keys, self.proofs = {}, {}, {}
        self.sources = {}
        self.tier, self.reason = "critical", "no-units"
        self.test_edits = set()
        if "final_scope" in p:
            self.tier, self.reason = p["final_scope"]["tier"], p["final_scope"]["reason"]
        if not self.units:
            return
        old = baseline(root, cfg)
        task = ws.read(root, flow.TASK) if "task" in p else {}
        required = set(spec.get("required", [])) | set(cfg.get("preflight", {}).get("required", []))
        contract = {r["source"] for r in task.get("requirements", [])}
        protected = required | set(cfg["artifacts"])
        protected.update(c["argv"][-1] for c in cfg["checks"] + cfg["models"]
                         + cfg.get("preflight", {}).get("adapters", []))
        self.scope = {k: v for k, v in files.items() if k != flow.TASK}
        domain = (lanes.digest(lanes.Queue(root, cfg["delivery"]).folder) if "delivery" in cfg
                  else ws.checkout(root))
        self.policy = digest([cfg, p["level"], p["obligations"], runtime(), files[ws.LOCK], domain,
                              {k: files[k] for k in protected if k in files},
                              sorted(self.scope)])
        protected.update(contract)
        protected.update(old.get("contract", []))
        self.shapes = {}
        owners = {}
        for key, area in self.areas.items():
            for path in area["files"]:
                owners.setdefault(path, set()).add(key)
                self.shapes[path] = shape(root, path, area["tier"])
        deps = {}
        for name, unit in self.units.items():
            keys = set(unit["areas"])
            for path in unit["inputs"]:
                keys.update(owners.get(path, []))
            deps[name] = closure(self.areas, keys)
            inputs = set(unit["inputs"]) | {path for key in deps[name] for path in self.areas[key]["files"]}
            self.inputs[name] = sorted(inputs)
            self.keys[name] = digest([self.policy, name, self.p["inputs"][name], {k: files[k] for k in inputs}])
        if self.detail:
            self.fields = precision.observe(root, self.scope, self.detail["targets"])
            for suite, cases in self.suites.items():
                for case, refs in cases.items():
                    need(all(self.detail["targets"][r]["file"] in self.inputs[suite]
                             for r in refs if r != "*"), "Case reads an input outside its isolated unit")
        if diagnostic:
            return
        previous = old.get("files", {})
        changed = {k for k, val in self.scope.items() if previous.get(k) != val}
        self.body = dict(candidate=p["candidate"], freeze=digest(stamp), policy=self.policy,
                         checkout=ws.checkout(root), contract=sorted(contract),
                         files=self.scope, shapes=self.shapes, proofs=self.proofs)
        if self.detail:
            self.control = calibration.state(root, cfg)
            self.body.update(control_epoch=self.control["epoch"], fields=self.fields, cycle={"at": int(time.time()), "count": 0})
        exact = old.get("candidate") == p["candidate"] and old.get("freeze") == digest(stamp)
        from escalation import assess
        risk = assess(task=task, changed=changed)["risk"]
        self.test_edits = changed.intersection(spec.get("isolated_tests", ()))
        affected = {key for path in changed for key in owners.get(path, [])}
        tiers = [self.areas[k]["tier"] for k in affected]
        self.reason = "fresh"
        if self.detail and self.control["pending"]:
            self.reason = "control-pending"
            return
        if self.detail and old and old.get("control_epoch") != self.control["epoch"]:
            self.reason = "control-changed"
            return
        if p["level"] == "release" or task.get("two_pass") or reason == "regression":
            self.reason = "mandatory-full"
            return
        if reason == "environment" or (not exact and stamp.get("cause") in ("environment", "evidence")):
            self.reason = "reset"
            return
        if old.get("policy") != self.policy or self.scope.keys() != previous.keys():
            self.reason = "baseline-or-policy"
            return
        if self.detail:
            boundary = self.detail.get("boundaries", {})
            self.boundaries = {boundary[n] for n in changed if n in boundary}
            if self.boundaries:
                self.reason = "declared-boundary"
                return
            if not forecast and precision.due(old.get("cycle"), self.detail):
                self.reason = "periodic-regression"
                return
            if changed & self.fields.keys():
                if not changed <= self.fields.keys():
                    self.reason = "mixed-change"
                    return
                for path in changed:
                    edits = precision.changed(old.get("fields", {}).get(path), self.fields[path])
                    if not edits:
                        self.reason = "unproven-presentation"
                        return
                    self.edits.update(edits)
        if exact and not old.get("seal"):
            self.reason = "resume"
        elif (risk == "critical" or "critical" in tiers or changed & protected
              or not changed <= owners.keys() or any((SENSITIVE.search(n) and n not in self.test_edits) or n.startswith(".loom/")
              or self.scope[n][1] != previous[n][1] for n in changed)
              or any(not any(k in d for d in deps.values()) for k in affected)):
            self.reason = "protected-or-unknown"
            return
        elif any(self.areas[k]["tier"] in ("visual", "editorial") and
                 (not self.shapes[n] or self.shapes[n] != old["shapes"].get(n))
                 for n in changed if n not in self.fields for k in owners[n]):
            self.reason = "unproven-presentation"
            return
        else:
            self.tier = max(tiers or ["integration"], key=list(BUDGETS).index)
            if len(affected) > 1 or risk != "routine":
                self.tier = "integration"
            self.reason = "mapped" if changed else "same-inputs"
        if self.detail:
            self.body["cycle"] = dict(old["cycle"])
        forced = set(p.get("task", {}).get("requirements", {}).values())
        for name, key in self.keys.items():
            if self.test_edits.intersection(self.inputs[name]):
                continue
            proof = old["proofs"].get(name)
            if name in self.suites:
                if name not in forced and type(proof) is dict:
                    self.select(name, proof, exact)
                continue
            if (name not in forced and type(proof) is dict and proof.get("key") == key
                    and type(proof.get("passed")) is int and proof["passed"] > 0
                    and re.fullmatch("[a-f0-9]{32}", str(proof.get("run", "")))):
                self.proofs[name] = proof
                self.sources[name] = "resumed" if exact else "inherited"

    def case_key(self, name, case):
        reads = self.suites[name][case]
        values = {}
        for path in self.inputs[name]:
            state = self.fields.get(path)
            if not state or "*" in reads:
                values[path] = self.scope[path]
            else:
                values[path] = [self.scope[path][1], state["shape"],
                                {k: v for k, v in state["fields"].items() if k in reads}]
        return digest([self.policy, name, self.p["inputs"][name], case, values])

    def select(self, name, proof, exact):
        cases = self.suites[name]
        items = proof.get("cases")
        if type(items) is not dict or set(items) != set(cases) or proof.get("passed") != len(cases):
            return
        # All other edits require a full pass of each affected suite.
        if not self.edits and proof.get("key") != self.keys[name]:
            return
        force = set(precision.affected(cases, self.edits))
        for case, row in items.items():
            if (case not in force and type(row) is dict and set(row) == {"key", "run"}
                    and row["key"] == self.case_key(name, case)
                    and re.fullmatch("[0-9a-f]{32}", str(row["run"]))):
                self.retained[name][case] = row
        self.selected[name] = sorted(cases.keys() - self.retained[name].keys())
        if not self.selected[name]:
            self.proofs[name] = dict(proof, key=self.keys[name])
            self.sources[name] = "resumed" if exact else "inherited"

    def rationale(self, names):
        """Show why each adapter appears without claiming that a broad mapping is necessary."""
        p, cfg = self.p, self.cfg
        scope = p.get("final_scope", {})
        impact = scope.get("impact", {})
        spec = cfg.get("preflight", {})
        requirements = p.get("task", {}).get("requirements", {})
        import components
        mutations = scope.get("mutations", {})
        covers = {c["id"]: c["covers"] for c in cfg["checks"]}
        reasons = {}
        for name in sorted(names):
            basis = {}
            links = [r for r, check in requirements.items() if name in components.proofs(cfg, check)]
            if links:
                basis["requirements"] = sorted(links)
            areas = {a["id"]: impact["inputs"][a["id"]] for a in spec.get("areas", [])
                     if name in a["tests"] and a["id"] in impact.get("inputs", {})}
            if areas:
                basis["areas"] = areas
            if name in mutations:
                basis["detectors"] = mutations[name]
            detected = sorted(m for m, tests in mutations.items() if name in tests)
            if detected:
                basis["mutations"] = detected
            if name in p["models"]:
                basis["model"] = name
            if name in cfg.get("admission", {}).get("probes", []):
                basis["readiness"] = "stop before qualification if the adapter is unavailable"
            if name in spec.get("always", []):
                basis["policy"] = "preflight.always"
            if name in covers:
                basis["obligations"] = sorted(set(covers[name]).intersection(p["obligations"]))
            if not any(basis.values()):
                basis["review"] = "Identify the risk and affected consumer before running this adapter"
            reasons[name] = basis
        return reasons

    def describe(self):
        early = set(self.cfg.get("preflight", {}).get("always", []))
        final = set(self.p["checks"]) | set(self.p["models"])
        probes = set(self.cfg.get("admission", {}).get("probes", []))
        extra = dict(justifications=self.rationale(early | final | probes))
        if "final_scope" in self.p:
            extra["final_scope"] = self.p["final_scope"]
        if self.test_edits:
            extra["changed_test_consumers"] = sorted(n for n, files in self.inputs.items()
                                                      if self.test_edits.intersection(files))
        if self.detail:
            kinds = {k: self.detail["targets"][k]["kind"] for k in sorted(self.edits)}
            fresh = final - self.sources.keys()
            costs = {k: v for k, v in self.detail["costs"].items() if k in fresh}
            change_types = set(kinds.values()) | self.boundaries
            if self.reason == "unproven-presentation":
                change_types.add("unknown-behavior")
            extra.update(control_epoch=self.control["epoch"], targets=kinds, change_types=sorted(change_types), cases=self.selected,
                         kept={n: len(rows) for n, rows in self.retained.items()},
                         costs=costs, estimated_heavy_seconds=sum(v["seconds"] for v in costs.values()))
        return dict(**extra, prerequisites=sorted((early - final) | probes), candidate=self.p["candidate"], tier=self.tier, reason=self.reason,
                    target_seconds=120 if self.edits and self.tier == "visual" else BUDGETS[self.tier],
                    fresh=sorted(final - self.sources.keys()),
                    inherited=sorted(n for n in self.sources if self.sources[n] == "inherited"),
                    resumed=sorted(n for n in self.sources if self.sources[n] == "resumed"),
                    admission=False)

    def begin(self, record):
        record["execution"] = dict(self.describe(), proofs=self.proofs)
        if self.units:
            self.body["run"] = record["run"]
            save(self.root, LOCAL, self.body)

    def batch(self, names, checks, record, attempt):
        jobs = []
        for name in names:
            if name in self.sources:
                record["checks"][name] = dict(passed=self.proofs[name]["passed"], failed=0, skipped=0)
            else:
                jobs.append(name)
        import resources
        while jobs:
            jobs = resources.order(self.cfg, jobs, self.root)
            with admission.slots(self.root, self.p, self.cfg, jobs, attempt, isolated=True) as grant:
                group = jobs[:grant["workers"]]
                del jobs[:len(group)]
                if self.diagnostic:
                    self.revoke(group)
                stages = {n: {} for n in group}
                watches = {n: (self.detail["targets"], {}) for n in group if n in self.suites
                           and self.detail.get("monitor")}
                with worker.pool(max_workers=len(group)) as pool:
                    pending = {n: pool.submit(isolated_check, self.root, checks[n],
                               self.inputs[n], self.files, stages[n],
                               (self.suites[n], self.selected[n]) if n in self.suites else None,
                               watches.get(n))
                               for n in group}
                for n in group:
                    if n in self.suites:
                        stages[n]["selection"] = digest(self.selected[n])
                attempt.row["stages"].extend(stages.values())
                attempt.flush()
                for n, job in pending.items():
                    error = job.exception()
                    if isinstance(error, calibration.FailedCases) and self.shadow.get(n, set()) & error.failed:
                        calibration.fence(self.root, self.cfg, miss=True)
                        raise ValueError("Cold check caught a retained test. Repair the dependency map")
                for n, (_, trace) in watches.items():
                    if not pending[n].exception():
                        if calibration.diverges(self.suites[n], self.selected[n], trace):
                            calibration.fence(self.root, self.cfg, miss=True)
                            raise ValueError("Observed new dependencies. Inspect calibrate observe")
                for n, job in pending.items():
                    if not job.exception():
                        result = record["checks"][n] = job.result()
                        if not self.diagnostic:
                            proof = self.proofs[n] = dict(key=self.keys[n], passed=result["passed"], run=record["run"])
                            if n in self.suites:
                                rows = dict(self.retained[n])
                                for case in self.selected[n]:
                                    rows[case] = dict(key=self.case_key(n, case), run=record["run"])
                                need(set(rows) == set(self.suites[n]), "Incomplete case inventory")
                                proof.update(cases=rows, passed=len(rows))
                                result["passed"] = len(rows)
                if not self.diagnostic:
                    save(self.root, LOCAL, self.body)
                for job in pending.values():
                    job.result()

    def revoke(self, group):
        # A diagnostic can invalidate an earlier success, even if the process exits mid-check.
        body = baseline(self.root, self.cfg)
        if body and set(group).intersection(body["proofs"]):
            for name in group:
                body["proofs"].pop(name, None)
            body.pop("seal", None)
            body["checkout"] = ws.checkout(self.root)
            save(self.root, LOCAL, body)

    def complete(self, record):
        need(set(self.proofs) == set(self.units), "Missing isolated checks")
        if self.detail:
            self.body["cycle"]["count"] += 1
            save(self.root, LOCAL, self.body)
        record["execution"]["digest"] = execution_digest(record)


def execution_digest(record):
    data = record["execution"]
    # Without a required review before the run there is no freeze to bind.
    return digest([record["run"], record.get("freeze"), {k: v for k, v in data.items() if k != "digest"}])


def verify(root, p, cfg, record):
    if not cfg["admission"].get("units"):
        return
    data = record["execution"]
    proofs = data["proofs"]
    need(set(proofs) == set(cfg["admission"]["units"])
         and data["digest"] == execution_digest(record)
         and all(proof["passed"] == record["checks"][n]["passed"] for n, proof in proofs.items()),
         "Check unit receipts")
    files = {}
    need(ws.plan(root, p["level"], snapshot=files)[0] == p, "Project drift")
    plan = Plan(root, p, cfg, files, {})
    need(all(plan.keys[n] == proof["key"] for n, proof in proofs.items()), "Unit environment drift")
    if plan.detail:
        calibration.verify(root, cfg, data)
        views = plan.detail["views"]
        need(set(data["renders"]) == set(views), "Missing visual checks")
        for guard, ids in views.items():
            precision.verify_views(ids, data["renders"][guard])
        need(set(data["cases"]) == set(plan.suites) == set(data["kept"]), "Unbound case selection")
        for name, cases in plan.suites.items():
            selected = data["cases"][name]
            rows = proofs[name]["cases"]
            need(set(rows) == set(cases) and len(cases) == proofs[name]["passed"]
                 and selected == sorted(k for k, v in rows.items() if v["run"] == record["run"])
                 and set(precision.affected(cases, set())) <= set(selected)
                 and data["kept"][name] == len(rows) - len(selected)
                 and all(r["key"] == plan.case_key(name, k) and re.fullmatch("[a-f0-9]{32}", r["run"])
                         for k, r in rows.items()), "Invalid case evidence")
