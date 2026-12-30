"""Trusted native check protocol. The public CLI only explains dependency graphs."""

from collections import defaultdict
from contextlib import ExitStack
from pathlib import Path
import json
import time

import dependency_graph as graph
from evidence_store import HEX, Store
from intake import read_local
import lanes
import resources
from workspace import VERSION, digest, need, parse


def register(sub):
    p = sub.add_parser("incremental", allow_abbrev=False, help="Explain native impact without granting admission")
    p.add_argument("--input", required=True)
    p.add_argument("--previous")
    p.add_argument("--pin")
    p.add_argument("--explain", metavar="UNIT")


def command(root, a):
    def load(path):
        return parse(read_local(root, path, 4 * 1024 * 1024).decode("utf-8-sig"))

    current = load(a.input)
    previous = load(a.previous) if a.previous else None
    result = graph.analyze(current, previous, a.pin or "0" * 64)
    if a.explain:
        result["units"] = {a.explain: result["units"][a.explain]}
    return dict(result, pin=graph.fingerprint(current), admission=False, evidence_checked=False)


def binding(snapshot):
    # JSON canonicalization sorts object keys. Bind the ordered discovery sequence separately.
    return digest([snapshot, list(snapshot["inventory"])])


def _name(value):
    return isinstance(value, str) and 0 < len(value.strip()) <= 512


def _outcome(result, unit):
    """Every discovered case must produce its own positive terminal result in order."""
    wanted = "killed" if unit["kind"] == "mutation" else "passed"
    return (type(result) is dict and set(result) == {"complete", "cases", "unstable"}
            and result["complete"] is True and result["unstable"] is False
            and result["cases"] == [[test, wanted] for test in unit["tests"]])


def _metrics(events):
    # Events may overlap in an adapter. Split the union, giving computation precedence.
    totals = dict(compute=0.0, resources=0.0, queue=0.0)
    changes = defaultdict(list)
    for kind, start, end in events:
        changes[start].append((kind, 1))
        changes[end].append((kind, -1))
    active = defaultdict(int)
    previous = 0
    for end in sorted(changes):
        for kind in totals:
            if active[kind]:
                totals[kind] += end - previous
                break
        for kind, step in changes[end]:
            active[kind] += step
        previous = end
    return totals


class Engine:
    """Instantiate from the independent controller, never from project-supplied instructions."""

    def __init__(self, root, home, project, snapshot, *, pin, review,
                 limits=None, period=10, sample=7, max_age=86400, staged=None):
        self.root = Path(root).resolve(strict=True)
        home = Path(home)
        need(self.root.is_dir() and self.root != home and self.root not in home.parents
             and home not in self.root.parents, "Separate the candidate and the controller")
        need(_name(project) and HEX.fullmatch(pin) and HEX.fullmatch(review)
             and callable(snapshot), "Identify the project, approved map and independent review")
        need(all(type(v) is int and v > 0 for v in (period, sample, max_age)), "Positive control limits required")
        need(staged is None or HEX.fullmatch(staged), "Invalid staged proof")
        self.staged = staged
        self.pin, self.probe = pin, snapshot
        self.limits = {"resources": limits or {}}
        self.period, self.sample, self.max_age = period, sample, max_age
        self.store = Store(home, project)
        self.rule = digest([VERSION, project, pin, review, period, sample, max_age, self.limits])
        self.policy_key = ["control", self.rule]

    def snapshot(self):
        s = parse(json.dumps(self.probe(), allow_nan=False))
        need(set(s) == {"candidate", "base", "inventory", "environment", "policy", "graph"}
             and HEX.fullmatch(s["candidate"]) and _name(s["base"]) and HEX.fullmatch(s["policy"])
             and type(s["environment"]) is dict and s["environment"]
             and all(_name(k) and _name(v) for k, v in s["environment"].items()),
             "Missing native candidate, base, policy or runtime identity")
        units = s["graph"]["units"]
        inventory = s["inventory"]
        need(type(inventory) is dict and inventory and inventory == {k: v["tests"] for k, v in units.items()},
             "Graph must cover the independent native inventory exactly")
        resources.validate(self.limits, set(inventory))
        return s

    def _state(self, db):
        return self.store.get(db, self.policy_key) or dict(count=0, blocked=False, calibrated={}, pending={})

    def _epoch(self, db, key):
        # A negative generation is an unfinished replacement. Only the holder of
        # the identical-input lease can finish it or recover after interruption.
        return self.store.get(db, ["failure", self.rule, key]) or 0

    def _current_epochs(self, db, report):
        # Recheck under the transaction that issues, consumes or publishes the report.
        for name in report["objects"]:
            row = report["plan"]["units"][name]
            need(row["epoch"] >= 0 and row["epoch"] == self._epoch(db, row["key"]),
                 "A later native check is unresolved or failed for " + name + ". Recheck affected work")

    def _receipt(self, address, key, name, unit, epoch):
        if not address:
            return None
        receipt = self.store.load(address)
        if (receipt and receipt["rule"] == self.rule and receipt["unit"] == name and receipt["key"] == key
                and receipt.get("epoch") == epoch and 0 <= time.time() - receipt["finished"] <= self.max_age
                and _outcome(receipt["result"], unit)):
            return receipt
        return None

    def _design(self, s, attempt, mode):
        need(_name(attempt) and mode in ("shadow", "enabled", "full"), "Use a distinct native attempt ID")
        stamp = binding(s)
        run = digest([self.rule, stamp, attempt, mode, self.staged])
        units = s["graph"]["units"]
        with self.store.write() as db:
            control = self._state(db)
            previous = self.store.get(db, ["accepted", self.rule])
            if self.staged:
                prior = self.store.get(db, ["staged", self.rule, self.staged])
                if prior and prior["generation"] == control["count"]:
                    previous = prior
            checkpoint = self.store.get(db, ["resume", run]) or {}
        old = previous["snapshot"] if previous else None
        analysis = graph.analyze(s["graph"], old and old["graph"], self.pin)
        full = list(analysis["full"])
        if old:
            if old["environment"] != s["environment"] or old["policy"] != s["policy"]:
                full.append("native policy or environment changed")
            if previous["order"] != list(s["inventory"]):
                full.append("native discovery order changed")
        if control["blocked"]:
            full.append("quarantined rule needs a new independent review")
        # A competing control forbids inheritance but must never mask a comparison failure.
        paused = ["another comparison is unresolved"] if control["pending"].keys() - {run} else []
        due = (control["count"] + 1) % self.period == 0
        global_checks = {"full": ["explicit full run"], "shadow": ["shadow reference run"],
                         "enabled": ["periodic control"] if due else []}[mode]
        scope = digest([self.rule, s["policy"], s["environment"], list(s["inventory"])])
        maps_ready = (not (set(full) - {"no baseline"}) and graph.fingerprint(s["graph"]) == self.pin
                      and not s["graph"].get("unknown"))
        plans = {}
        keys = {n: digest([scope, n, v["key"]]) for n, v in analysis["units"].items()}
        with self.store.write() as db:
            epochs = {n: self._epoch(db, key) for n, key in keys.items()}
        for name, item in analysis["units"].items():
            unit = units[name]
            key, epoch = keys[name], epochs[name]
            reasons = list(dict.fromkeys(full + item["reasons"]))
            if unit["fresh"] or not unit["isolated"] or item["unknown"]:
                reasons.append("fresh, opaque or unresolved boundary")
            prior = previous and previous["objects"].get(name)
            proof = self._receipt(prior, key, name, unit, epoch)
            if not proof:
                reasons.append("no matching, intact and current native proof")
            possible = not reasons and proof and proof["run"] != run
            predicted = bool(possible)
            reasons.extend(paused + global_checks)
            if predicted:
                if control["calibrated"].get(name) != key:
                    reasons.append("no verified shadow comparison")
                if int(digest([run, name])[:12], 16) % self.sample == 0:
                    reasons.append("control sample")
            resume = checkpoint.get(name)
            saved = self._receipt(resume, key, name, unit, epoch)
            status = "executed"
            source = None
            independent = maps_ready and unit["isolated"] and not item["unknown"]
            if (independent and not unit["fresh"] and saved and saved["run"] == run
                    and saved["generation"] == control["count"] and not control["pending"].get(run)):
                status, source = "resumed", resume
                reasons = ["same confirmed attempt and inputs"]
            elif predicted and not reasons:
                status, source = "inherited", prior
                reasons = ["accepted origin, calibrated isolation and identical inputs"]
            cost = previous and previous["seconds"].get(name)
            plans[name] = dict(key=key, epoch=epoch, independent=independent, status=status, object=source, predicted=predicted,
                               compare=prior if predicted else None, unknown=item["unknown"],
                               # An interrupted comparison still belongs to this exact attempt,
                               # even when its own pending marker has retired the old proof.
                               monitor=(predicted or control["calibrated"].get(name) == key
                                        or name in control["pending"].get(run, ())),
                               closure=item["closure"], reasons=list(dict.fromkeys(reasons)),
                               estimate_s=cost if status == "executed" else 0)
        costs = [v["estimate_s"] for v in plans.values()]
        return dict(run=run, mode=mode, binding=stamp, attempt=attempt, candidate=s["candidate"],
                    base=s["base"], changed=analysis["changed"], indirect=analysis["indirect"],
                    full=full + paused + global_checks, units=plans, estimate_s=sum(costs) if None not in costs else None,
                    admission=False, generation=control["count"], order=list(s["inventory"]),
                    previous_candidate=old and old["candidate"], base_changed=bool(old and old["base"] != s["base"]))

    def plan(self, attempt, mode="shadow", explain=None):
        plan = self._design(self.snapshot(), attempt, mode)
        if explain is not None:
            plan["units"] = {explain: plan["units"][explain]}
        return plan

    def _current(self, plan):
        need(binding(self.snapshot()) == plan["binding"], "Native candidate or environment changed. Replan in isolation")

    def _checkpoint(self, plan, name, address):
        with self.store.write() as db:
            row = plan["units"][name]
            need(self._epoch(db, row["key"]) == -row["epoch"] - 1, "Lost native execution marker")
            self.store.set(db, ["failure", self.rule, row["key"]], row["epoch"])
            key = ["resume", plan["run"]]
            record = self.store.get(db, key) or {}
            if address:
                record[name] = address
            else:
                record.pop(name, None)
            self.store.set(db, key, record)

    def _control(self, plan, name, action):
        with self.store.write() as db:
            row = plan["units"][name]
            key = row["key"]
            if action == "begin":
                # Persist the fence before the worker can fail, even on cold runs.
                # An interrupted predecessor permanently retires its old generation.
                row["epoch"] = abs(self._epoch(db, key))
                self.store.set(db, ["failure", self.rule, key], -row["epoch"] - 1)
            elif action in ("miss", "failed"):
                self.store.set(db, ["failure", self.rule, key], row["epoch"] + 1)
            if not row["monitor"]:
                return
            data = self._state(db)
            pending = set(data["pending"].get(plan["run"], []))
            if action == "begin":
                pending.add(name)
            else:
                pending.discard(name)
            if pending:
                data["pending"][plan["run"]] = sorted(pending)
            else:
                data["pending"].pop(plan["run"], None)
            if action == "miss":
                data["blocked"] = True
            self.store.set(db, self.policy_key, data)

    def _save(self, plan, name, s, result, elapsed):
        row = plan["units"][name]
        proof = dict(rule=self.rule, version=VERSION, unit=name, key=row["key"], epoch=row["epoch"], run=plan["run"],
                     generation=plan["generation"],
                     binding=plan["binding"], origin=s["candidate"], base=s["base"], policy=s["policy"],
                     environment=s["environment"], definition=s["graph"]["units"][name],
                     inputs={n: s["graph"]["nodes"][n] for n in row["closure"]},
                     result=result, finished=time.time(), seconds=elapsed)
        address = self.store.blob(proof)
        self._checkpoint(plan, name, address)
        return address

    # The controller never runs commands supplied by the dependency graph.

    def _claim(self, pending, plans, queued):
        """Try each compatible lane before waiting. Never sleep with a worker lease."""
        wait = self.limits["resources"].get("wait_seconds", 30)
        deadline = time.monotonic() + wait
        busy = "Worker queue busy. Resume the same native attempt"
        reason = busy
        settings = {"resources": dict(self.limits["resources"], wait_seconds=0)}
        start = time.monotonic()
        events = []
        delay = 0.025
        while True:
            blocked = "resources"
            unavailable = {}
            failure = pressure = None
            for name in resources.order(self.limits, pending, self.root):
                shape = digest(resources._request(settings["resources"], name))
                if shape in unavailable:
                    for lane in unavailable[shape]:
                        queued[lane].add(name)
                    continue
                with ExitStack() as claim:
                    key = "job-" + plans[name]["key"]
                    if not resources._claim(claim, self.store.home, key):
                        blocked = "queue"
                        queued["identical"].add(name)
                        continue
                    reasons = set()
                    try:
                        claim.enter_context(resources.slots(self.root, settings, [name], blocked=reasons))
                    except ValueError as exc:
                        if isinstance(exc, resources.MemoryPressure):
                            pressure = str(exc) + f". Wait limit {wait}s"
                        elif str(exc).startswith("Insufficient or unknown"):
                            # Another shape may still fit on this pass.
                            failure = str(exc)
                        elif not str(exc).startswith(("Worker capacity busy", "Check busy")):
                            raise
                        unavailable[shape] = reasons or {"allocator"}
                        for lane in unavailable[shape]:
                            queued[lane].add(name)
                        continue
                    now = time.monotonic()
                    need(not wait or now < deadline, reason)
                    events.append(("resources", start, now))
                    return name, claim.pop_all(), events
            if failure:
                raise ValueError(failure)
            reason = pressure or busy
            need(time.monotonic() < deadline, reason)
            time.sleep(min(delay, max(0, deadline - time.monotonic())))
            delay = min(0.25, delay * 2)
            now = time.monotonic()
            need(now < deadline, reason)
            events.append((blocked, start, now))
            start = now

    def run(self, attempt, execute, mode="shadow", *, preview=None, early=False):
        """Run one serial, resource-aware worker. Only an isolated native worker may execute cases."""
        start = time.monotonic()
        s = self.snapshot()
        frozen = binding(s)
        token = digest([self.rule, frozen, attempt, mode, self.staged])
        with lanes.lock(self.store.home, "attempt-" + token, wait=60):
            events = [("queue", start, time.monotonic())]
            plan = self._design(s, attempt, mode)
            with self.store.write() as db:
                need(not self.store.get(db, ["issued", token]), "Attempt complete. Verify it or start a new attempt")
                stale = self.store.get(db, ["resume", token]) or {}
                # Revoke any invalid checkpoint before re-execution, even if the process is interrupted.
                keep = {n: v for n, v in stale.items() if plan["units"][n]["status"] == "resumed"}
                if keep != stale:
                    self.store.set(db, ["resume", token], keep)
                    self.store.set(db, ["prepared", token], None)
            if preview:
                preview(parse(json.dumps(plan)))
            self._current(plan)
            rows = plan["units"]
            pending, failed, objects, matched, misses = [], [], {}, [], []
            first = None
            measured = {}
            repeated = 0.0
            trusted = not (set(plan["full"]) - {"no baseline", "shadow reference run"})
            for name in plan["order"]:
                item, unit = rows[name], s["graph"]["units"][name]
                if early and (not trusted or not item["independent"]):
                    break
                if early and unit["fresh"]:
                    continue
                if item["status"] == "executed":
                    pending.append(name)
                else:
                    objects[name] = item["object"]
            queued = defaultdict(set)
            while pending:
                # Opaque groups are order barriers even during a cold reference run.
                stop = next((i for i, n in enumerate(pending) if not rows[n]["independent"]), len(pending))
                name, lease, waits = self._claim(pending[:max(1, stop)], rows, queued)
                events.extend(waits)
                pending.remove(name)
                with lease:
                    self._current(plan)
                    unit, row = s["graph"]["units"][name], rows[name]
                    comparison = row["monitor"]
                    self._control(plan, name, "begin")
                    before = time.monotonic()
                    try:
                        result = execute(name)
                        after = time.monotonic()
                        events.append(("compute", before, after))
                        measured[name] = (before, after)
                        if plan["base_changed"] and row["estimate_s"] is not None:
                            repeated += after - before
                        if first is None:
                            first = after - start
                        self._current(plan)
                        if not _outcome(result, unit):
                            failed.append(name)
                            if comparison:
                                misses.append(name)
                            self._control(plan, name, "miss" if comparison else "failed")
                            continue
                        objects[name] = self._save(plan, name, s, result, after - before)
                        if comparison:
                            if row["predicted"]:
                                matched.append(name)
                            self._control(plan, name, "match")
                    except BaseException:
                        self._control(plan, name, "miss" if comparison else "failed")
                        raise
            self._current(plan)
            counts = {k: sum(r["status"] == k and (n in objects or n in failed)
                             for n, r in rows.items()) for k in ("executed", "resumed", "inherited")}
            timings = _metrics(events)
            timings.update(total=time.monotonic() - start, first_diagnostic=first, saved=None,
                           repeated_after_base=repeated)
            missing = sorted(set(rows) - objects.keys() - set(failed))
            timings["potential_compute"] = sum(end - begin for n, (begin, end) in
                                               measured.items() if n in matched)
            report = dict(plan=plan, objects=objects, counts=dict(counts, required=len(rows),
                          failed=len(failed), unconfirmed=len(missing)), failed=failed, missing=missing,
                          seconds=timings, queues={k: sorted(v) for k, v in queued.items()},
                          compared=matched, misses=misses, admission=False,
                          complete=not (early or failed or missing))
            if report["complete"] or (early and not failed and objects):
                self._inspect(report, s, partial=early)
                with self.store.write() as db:
                    state = self._state(db)
                    self._current_epochs(db, report)
                    self._valid_generation(plan, state)
                    self.store.set(db, ["prepared" if early else "issued", token], digest(report))
            return report

    def _valid_generation(self, plan, state):
        if any(row["status"] != "executed" for row in plan["units"].values()):
            need(not state["blocked"] and not state["pending"] and state["count"] == plan["generation"],
                 "Control or accepted base changed. Replan the combined version")

    def _inspect(self, report, s, partial=False):
        p = report["plan"]
        need((report["complete"] or partial) and not report["failed"] and (not report["missing"] or partial)
             and p["binding"] == binding(s) and p["candidate"] == s["candidate"]
             and set(report["objects"]) | set(report["missing"]) == set(p["units"]) == set(s["inventory"])
             and p["order"] == list(s["inventory"]), "Incomplete or stale native report")
        durations = {}
        for name, address in report["objects"].items():
            row = p["units"][name]
            proof = self._receipt(address, row["key"], name, s["graph"]["units"][name], row["epoch"])
            need(proof and (row["status"] == "inherited" and row["object"] == address
                            or proof["run"] == p["run"] and proof["binding"] == p["binding"]),
                 "Missing, invalid or expired native evidence")
            durations[name] = proof["seconds"]
        return durations

    def verify(self, report):
        """Authenticate full native coverage. No review or admission authority."""
        s = self.snapshot()
        self._inspect(report, s)
        with self.store.write() as db:
            current = self.store.get(db, ["accepted", self.rule])
            self._current_epochs(db, report)
            state = self._state(db)
            if current and current["origin"] == digest(report):
                state["count"] = report["plan"]["generation"]
            self._valid_generation(report["plan"], state)
            need(self.store.get(db, ["issued", report["plan"]["run"]]) == digest(report),
                 "Report was not issued by this controller")
        return True

    def accept(self, report, verify_native):
        """Publish computation origins only after external verification of exact native acceptance."""
        self.verify(report)
        identity = digest(report)
        need(verify_native(parse(json.dumps(report))) is True and identity == digest(report),
             "Missing verified native acceptance")
        s = self.snapshot()
        durations = self._inspect(report, s)
        plan = report["plan"]
        with self.store.write() as db:
            state = self._state(db)
            self._current_epochs(db, report)
            self._valid_generation(plan, state)
            need(state["count"] == plan["generation"] and not state["pending"]
                 and self.store.get(db, ["issued", plan["run"]]) == identity,
                 "Concurrent or outstanding control. Refresh the plan")
            state["count"] += 1
            if plan["mode"] == "shadow" and not state["blocked"]:
                for name in report["compared"]:
                    state["calibrated"][name] = plan["units"][name]["key"]
            self.store.set(db, self.policy_key, state)
            self.store.set(db, ["accepted", self.rule],
                           dict(snapshot=s, order=list(s["inventory"]), objects=report["objects"],
                                seconds=durations, origin=identity))

    # A staged origin certifies individual computations and cannot be verified as a final report.
    def certify(self, report, verify_units):
        """Index externally accepted, isolated results before waiting for integration."""
        identity = digest(report)
        plan = report["plan"]
        with self.store.write() as db:
            self._current_epochs(db, report)
            need(not report["complete"] and report["objects"]
                 and self.store.get(db, ["prepared", plan["run"]]) == identity,
                 "Only controller-issued computations may be staged")
        s = self.snapshot()
        self._inspect(report, s, partial=True)
        need(verify_units(parse(json.dumps(report))) is True and identity == digest(report),
             "The native controller must verify the source units independently")
        s = self.snapshot()
        durations = self._inspect(report, s, partial=True)
        with self.store.write() as db:
            state = self._state(db)
            self._current_epochs(db, report)
            need(not state["blocked"] and not state["pending"] and state["count"] == plan["generation"],
                 "Refresh the source computations")
            self.store.set(db, ["staged", self.rule, identity],
                           dict(snapshot=s, order=list(s["inventory"]), objects=report["objects"],
                                seconds=durations, generation=plan["generation"], origin=identity))
        return identity

    def compare(self, reference, optimized):
        """Paired evidence measures controller time only, excluding external review or delivery."""
        self.verify(reference)
        self.verify(optimized)
        need(reference["plan"]["mode"] in ("shadow", "full")
             and reference["counts"]["executed"] == reference["counts"]["required"]
             and optimized["plan"]["mode"] == "enabled"
             and reference["plan"]["binding"] == optimized["plan"]["binding"],
             "Use fresh full and enabled runs for the same version")
        return dict(saved=reference["seconds"]["total"] - optimized["seconds"]["total"],
                    required=reference["counts"]["required"], admission=False)
