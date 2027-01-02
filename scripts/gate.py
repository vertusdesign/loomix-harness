"""Adapter protocol and fail-closed local evidence. Local receipts are not signatures."""

import json
from contextlib import contextmanager
import os
import secrets
import subprocess
import time

import admission as precheck
import check_inputs
import worker
from execution import qualify as verify_checkout

from models import generate
from workspace import CACHE, HOME, Stated, digest, inventory, need, parse, plan, read, safe, save, written

LIMIT = worker.PIPE_LIMIT


class Failed(ValueError):
    """The check ran and refused."""


def failure(argv, code, packet=None):
    """Say what kind of failure this is. Output can be private, so name the command that shows it."""
    import adapter
    import shlex
    import re
    ours = "{loom}/scripts/adapter.py" in argv
    human = adapter.direct(argv) if ours and "junit" not in argv else None
    reason = adapter.REASONS.get(code) if ours else None
    if ours and code == 25:
        return reason + ". Compare them with references/test-adapters.md"
    why = reason or "It ended with exit code %d" % code
    # A command can contain an inline program, private arguments or a temporary output path.
    # Render only the built-in discovery forms and simple local Python file invocations.
    show = human
    if (not show and len(argv) >= 2 and argv[0] == "{python}" and argv[-1].endswith(".py")
            and not argv[-1].startswith("-") and set(argv[1:-1]) <= {"-I", "-B", "-S"}):
        show = ["python" if os.name == "nt" else "python3", *argv[1:]]
    if not show or not all(re.fullmatch(r"[\w./*-]+", arg) for arg in show):
        return why + ". Review the configured command in .loom/project.json and run it privately"
    needs = "" if human or not packet else " with %s on standard input" % (
        json.dumps(packet) if set(packet) == {"id"} else "the packet from references/test-adapters.md")
    return "%s. To see the output run `%s`%s" % (why, shlex.join(show), needs)


def invoke(c, root, packet, *, isolated=False, owner=None):
    argv = [a.replace("{loom}", str(HOME)) for a in c["argv"]]
    argv[0] = check_inputs.launcher(root, argv[0])
    # The adapter starts the program after the first separator. Its interpreter has another name on each system.
    inner = argv.index("--") + 1 if "--" in argv else len(argv)
    if argv[inner:inner + 1] == ["{python}"]:
        argv[inner] = check_inputs.launcher(root, "{python}")
    try:
        wire = json.dumps(packet, ensure_ascii=True).encode("ascii")
        with worker.scratch(prefix="loom-cache-") as cache:
            if c["argv"][0] == "{python}":
                argv[1:1] = ["-X", "utf8", "-X", "pycache_prefix=" + cache]
            if isolated:
                system = ("SystemRoot", "WINDIR") if os.name == "nt" else ()
                env = {k: os.environ[k] for k in system if k in os.environ}
                env.update(HOME=cache, USERPROFILE=cache, TMP=cache, TEMP=cache, TMPDIR=cache)
            else:
                env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONPYCACHEPREFIX=cache)
            result = worker.run(
                argv, owner=owner,
                input=wire,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                cwd=root,
                timeout=c.get("timeout_seconds", 300),
                env=env,
            )
        if result.returncode:
            raise Failed("Check failed: %s. %s" % (c["id"], failure(c["argv"], result.returncode, packet)))
        need(len(result.stdout) <= LIMIT, "Too much output")
        return parse(result.stdout.decode("utf8"))
    except worker.Pending:
        raise
    except Failed as error:
        raise ValueError(str(error)) from None
    except subprocess.TimeoutExpired:
        raise ValueError("Adapter timed out: " + c["id"] + ". Review timeout_seconds in .loom/project.json") from None
    except (OSError, subprocess.SubprocessError, ValueError):
        raise ValueError("Check did not start or returned invalid JSON: %s. Compare its output with references/test-adapters.md"
                         % c["id"]) from None


class EnvironmentBlocked(Stated):
    """A required adapter could not exercise the product in this environment."""


@contextmanager
def observing(root, cfg, name):
    """Invalidate old evidence until a shared adapter completes successfully."""
    if "targets" not in cfg:
        yield
        return
    import targets
    prior = targets.failures(root, create=True)
    targets.mark(root, {**prior, name: secrets.token_hex(16)})
    try:
        yield
    except EnvironmentBlocked:
        # The adapter tested nothing. That says as little about older evidence as not starting it.
        targets.mark(root, prior)
        raise
    targets.mark(root, prior)


def available(data, name):
    """Every kind of adapter can say that it could not start."""
    if data == {"blocked": "environment"}:
        raise EnvironmentBlocked("Required environment unavailable: " + name)
    return data


def counts(data, name):
    available(data, name)
    text = "Incomplete or skipped: " + name
    need(type(data) is dict and set(data) == {"passed", "failed", "skipped"}
         and all(type(n) is int for n in data.values()),
         text + ". It must report passed, failed and skipped as whole numbers. See references/test-adapters.md")
    need(data["passed"] > 0 and data["failed"] == data["skipped"] == 0,
         text + ". It reported passed %(passed)d, failed %(failed)d, skipped %(skipped)d" % data)


def metrics(m):
    return dict(
        states=m["states"],
        edges=m["edges"],
        pairs=m["pairs"],
        routes=len(m["routes"]),
        steps=sum(map(len, m["routes"])),
    )


def validate(record, p, cfg):
    need(
        type(record) is dict
        and set(record) == ({"freeze"} if "freeze" in record else set())
        | ({"target_epoch"} if "targets" in cfg else set())
        | ({"execution"} if "execution" in record and "admission" in cfg else set())
        | ({"delivery"} if "delivery" in cfg else set()) | ({"candidate", "checks", "models", "run"} | ({"reports"} if "reports" in cfg else set()))
        and record["candidate"] == p["candidate"]
        and type(record["run"]) is str
        and len(record["run"]) == 32,
        "Wrong candidate",
    )
    need(
        type(record["checks"]) is dict and set(record["checks"]) == set(p["checks"]),
        "Check list changed",
    )
    if "final_scope" in cfg:
        need(digest(record.get("execution", {}).get("final_scope")) == digest(p["final_scope"]),
             "Final scope changed")
    for k, v in record["checks"].items():
        counts(v, k)
    expected = {c["id"]: metrics(generate(c["graph"])) for c in cfg["models"]}
    need(digest(expected) == digest(record["models"]), "Model coverage changed")


def run(root, p, cfg, trust, qualify, *, selected=None, reason="auto", source=None,
        files=None, mapped=False):
    from parallel import activity

    worker.ensure_clear(root)
    need(trust == p["candidate"], "Review the checkout and adapters first. Supply --trust with the full candidate")
    need(not qualify or selected is None, "Qualification cannot be filtered")
    if selected is None:
        need("documentation review" not in p["missing"], "Confirm mapped documents before full tests")
    from delivery import admission
    if selected is None and reason in ("regression", "environment"):
        need(p.get("final_scope", {}).get("mode") != "impact",
             "Request a full run before review. Record the uncertain risk and renew E1 and W1")
    protected = precheck.roles(p, cfg)
    stamp = None
    previous = precheck.current(root, p)
    need(previous.get("status") != "rejected",
         "The final review requested changes for exactly these files. Fix them or use admit reopen with the cause")
    if protected:
        need(previous.get("status") not in precheck.DONE, "Evidence already complete. Finish or admit reopen")
        if qualify or (selected is None and not p.get("task", {}).get("two_pass")):
            other = precheck.elsewhere(root, p, cfg, files) if files else None
            need(not other, other and other[0])
            stamp = precheck.frozen(root, p, cfg, starting=True)
    if qualify:
        need(not p["missing"], "Complete missing obligations in plan")
        verify_checkout(root, cfg)
    if reason == "regression":
        need(qualify, "Use qualify for a periodic regression")
    shadow = {}
    if qualify and cfg.get("admission", {}).get("precision"):
        import calibration
        shadow = calibration.before(root, cfg, reason, p, files, stamp or {})
    if reason in ("environment", "regression") and cfg.get("admission", {}).get("units"):
        # Fence old evidence before any queue, probe or readiness failure. Also mask shared baselines.
        import partitions
        save(root, partitions.LOCAL, {"reset": True})
    from timing import Attempt
    action = "qualify" if qualify else "test" if selected is None else "preflight"
    with activity(root):
        attempt = Attempt(root, p, cfg, action, reason, secrets.token_hex(16))
        try:
            manager = admission(root, cfg, qualify, not qualify and selected is None)
            with attempt.waiting("delivery", manager) as ticket:
                return _run(root, p, cfg, qualify, selected, reason, source, files, mapped,
                            ticket, stamp, attempt, shadow)
        except BaseException as error:
            attempt.finish("running" if isinstance(error, KeyboardInterrupt) else "failed")
            raise


def _run(root, p, cfg, qualify, selected, reason, source, files, mapped, ticket, stamp, attempt, shadow):
    from collections import deque
    from preflight import Diagnostics, required

    key = p["candidate"]
    since = time.time()
    record = dict(candidate=key, run=attempt.row["run"], checks={}, models={})
    if stamp:
        record["freeze"] = digest(stamp)
    if "delivery" in cfg:
        record["delivery"] = ticket
    path = CACHE + key + ".json"
    if "lite" in cfg or "final_scope" in cfg and "task" not in p:
        from flow import ACCEPTED
        safe(root, ACCEPTED).unlink(missing_ok=True)
    save(root, path, {"status": "incomplete"})
    spec = cfg.get("preflight", {})
    if "targets" in cfg:
        import targets
        record["target_epoch"] = digest(targets.failures(root, create=True))
    diagnostics = parts = None
    probed = set()
    try:
        with attempt.stage("composition"):
            if qualify:
                need(not p["missing"], "Complete missing obligations in plan")
            required(root, cfg)
            if selected is None and stamp:
                need(precheck.frozen(root, p, cfg) == stamp, "Stale review")
            if selected is None and (precheck.roles(p, cfg) or "resources" in cfg):
                if ticket:
                    need(plan(root, p["level"])[0] == p, "Project changed while queued")
                probed.update(precheck.readiness(root, p, cfg, attempt)["probes"])
                if probed:
                    need(plan(root, p["level"])[0] == p, "Project changed during readiness")
                    if stamp:
                        need(precheck.frozen(root, p, cfg) == stamp, "Stale review")
            if "admission" in cfg:
                import partitions
                if files is None:
                    files = {}
                    need(plan(root, p["level"], snapshot=files)[0] == p, "Changed before checks")
                parts = partitions.Plan(root, p, cfg, files, stamp or {}, reason, diagnostic=not qualify)
                if qualify or "final_scope" in cfg and selected is None:
                    parts.shadow = shadow
                    parts.begin(record)
            if source is not None or "reports" in cfg and selected is None:
                import receipts
                record["reports"] = receipts.prepare(root, cfg, source)
                if qualify and "freeze" in cfg["reports"]:
                    receipts.challenge(root, cfg, record["freeze"])
            if selected is not None and spec.get("isolated"):
                need(files is not None, "Missing isolated preflight inputs")
                diagnostics = Diagnostics(root, spec, files, mapped, attempt, p, cfg)
        always = spec.get("always", [])
        checks = {c["id"]: c for c in cfg["checks"]}
        models = {c["id"]: c for c in cfg["models"]}
        early = {c["id"]: c for c in spec.get("adapters", [])}
        if selected is None:
            order = deque(n for n in dict.fromkeys([*always, *p["checks"], *models]) if n not in probed)
        else:
            names = dict.fromkeys([*always, *early, *checks, *models])
            order = deque(n for n in names if n in selected)
        while order:
            name = order.popleft()
            if diagnostics and name in diagnostics.inputs:
                batch = [name]
                while (order and order[0] in diagnostics.inputs
                       and len(batch) < diagnostics.workers):
                    batch.append(order.popleft())
                diagnostics.batch(batch, early, record["checks"])
                continue
            if parts and name in parts.units:
                batch = [name]
                while order and order[0] in parts.units:
                    batch.append(order.popleft())
                parts.batch(batch, checks, record, attempt)
                continue
            with precheck.slots(root, p, cfg, [name], attempt), attempt.stage("adapter/" + name), observing(root, cfg, name):
                if name in models:
                    c = models[name]
                    m = generate(c["graph"])
                    actual = available(invoke(c, root, dict(id=name, routes=m["routes"])), name)
                    need(actual == m["expected"], "State trace mismatch: " + name)
                    record["models"][name] = metrics(m)
                else:
                    packet = {"id": name}
                    views = cfg.get("admission", {}).get("precision", {}).get("views", {}).get(name)
                    if views:
                        packet["views"] = views
                    result = available(invoke(checks.get(name) or early[name], root, packet), name)
                    if views:
                        import precision
                        need(type(result) is dict, "Expected render evidence")
                        renders = result.pop("renders", None)
                        precision.verify_views(views, renders)
                        if qualify:
                            record["execution"].setdefault("renders", {})[name] = renders
                    counts(result, name)
                    if name in checks or selected is not None:
                        record["checks"][name] = result
        with attempt.stage("recheck"):
            precheck.unchanged(root, p, since, "Project changed while testing")
            if selected is None:
                need(p["checks"] or p["models"], "No tests configured")
                validate(record, p, cfg)
                verify_reports(root, cfg, record)
            else:
                need(set(record["checks"]) | set(record["models"]) == selected,
                     "Incomplete preflight run")
                if diagnostics:
                    diagnostics.finish(record)
            if qualify:
                verify_checkout(root, cfg)
                if stamp:
                    need(precheck.frozen(root, p, cfg) == stamp, "Freeze changed")
                if parts:
                    parts.complete(record)
                from flow import compare
                compare(p, record)
                from delivery import recheck
                recheck(root, cfg, record, "qualify")
    except BaseException:
        if qualify and cfg.get("admission", {}).get("precision") and parts and not parts.diagnostic:
            if parts.reason == "periodic-regression":
                import calibration
                calibration.fence(root, cfg)
        raise
    status = "qualified" if qualify else "tested" if selected is None else "preflight-passed"
    attempt.finish(status)
    if selected is None:
        check_inputs.remember(root, cfg)
        save(root, path, dict(status=status, record=record, proof=digest([status, record])))
    return dict(status=status, **record)


def original(obj, purpose):
    """Detect damage before review or sealing, including a relabelled diagnostic."""
    need(obj.get("proof") == digest([purpose, obj["record"]]),
         "Original check evidence changed. For protected work use admit reopen --cause evidence before rerunning")


def verify_reports(root, cfg, record):
    if "targets" in cfg:
        import targets
        need(record.get("target_epoch") == digest(targets.failures(root)),
             "Target check failed or was interrupted. Reopen and requalify")
    if "reports" in cfg:
        from receipts import stamp
        need(stamp(root, cfg) == record.get("reports"), "Native receipts changed")


def evidence(root, p, cfg, command, candidate=None, reviewer=None, finding=None, role=None,
             decision="approve"):
    worker.ensure_clear(root)
    key = p["candidate"]
    path = CACHE + key + ".json"
    if p["missing"] or not safe(root, path).is_file():
        other = precheck.elsewhere(root, p, cfg, inventory(root))
        raise ValueError("No complete evidence. " + (
            other[0] if other else check_inputs.explain(check_inputs.drift(root, cfg)) or "Run qualify"))
    obj = read(root, path)
    if command == "review":
        finding = " ".join(finding.split())
        precheck.verdict(decision, finding)
    need(obj["status"] != "rejected", "The final review requested changes. Use admit reopen with the cause and fix them")
    need(obj["status"] in ("qualified", "reviewing", "reviewed", "sealed"), "Rerun qualify")
    original(obj, "qualified")
    verify_checkout(root, cfg)
    validate(obj["record"], p, cfg)
    if precheck.roles(p, cfg):
        frozen = precheck.frozen(root, p, cfg, promoted=command in ("verify", "release"))
        need(obj["record"].get("freeze") == digest(frozen), "Invalid or superseded pre-review")
        if "admission" in cfg:
            import partitions
            partitions.verify(root, p, cfg, obj["record"])
    verify_reports(root, cfg, obj["record"])
    from delivery import recheck
    recheck(root, cfg, obj["record"], command)
    if "task" in p:
        from flow import approvals, compare

        compare(p, obj["record"])
        result = approvals(root, p, obj, command, candidate, reviewer, finding, role, decision, cfg)
        if result:
            return result
    elif command == "review":
        need(
            obj["status"] == "qualified"
            and candidate == key
            and reviewer
            and finding
            and reviewer.strip()
            and (not precheck.roles(p, cfg) or reviewer.strip().casefold() not in frozen["authors"])
            and len(finding.strip()) >= 12,
            "Independent review and counterexample required",
        )
        if decision == "changes":
            return precheck.reject(root, p, cfg, obj, "independent", dict(reviewer=reviewer, finding=finding))
        obj.update(
            status="reviewed",
            review=dict(reviewer=reviewer, finding=finding, record=digest(obj["record"])),
        )
        save(root, path, obj)
        return {"status": "reviewed", "candidate": key}
    if "task" not in p and (p["review"] or "review" in obj):
        r = obj.get("review", {})
        need(
            obj["status"] in ("reviewed", "sealed")
            and r.get("record") == digest(obj["record"])
            and r.get("reviewer", "").strip()
            and len(r.get("finding", "").strip()) >= 12,
            "Independent review pending",
        )
    seal = digest([p, obj["record"], obj.get("reviews", obj.get("review"))])
    if command == "seal" and obj["status"] != "sealed":
        obj.update(status="sealed", seal=seal)
        save(root, path, obj)
        if "admission" in cfg:
            partitions.publish(root, p, cfg, obj)
    need(obj["status"] == "sealed" and obj["seal"] == seal, "Missing or changed seal")
    if command == "release":
        need(p["level"] == "release" and p["artifacts"], "Use release level with named artifacts")
    return dict(
        status="verified",
        seal=seal,
        **obj["record"],
        artifacts=p["artifacts"],
        review=obj.get("reviews", obj.get("review")),
    )
