"""Plan feedback independently of release evidence and serialize competing admissions."""

from contextlib import contextmanager, nullcontext

import lanes
import workspace as ws

BUDGETS = {"editorial": 180, "visual": 300, "module": 600, "integration": 900, "critical": None}


def register(sub):
    parser = sub.add_parser("delivery", allow_abbrev=False, help="Coordinate one integration branch")
    parser.add_argument("action", choices=("status", "reserve", "cancel", "ready", "combine", "rebuild", "withdraw", "candidates"))
    import combine
    combine.register_options(parser)
    parser.add_argument("--branch", default=None)
    parser.add_argument("--level", choices=ws.LEVELS)
    parser.add_argument("--include", action="append", default=[])


def available(queue, head, now):
    import combine
    offers = combine.load(combine.registry(queue), queue.key)
    ws.need(not any(o["head"] == head and o["issued"] <= now < o["expires"] for o in offers),
            "Already offered. Combine candidates or withdraw before separate qualification")


def status(root, branch):
    import combine
    import time
    queue = lanes.Queue(root, branch)
    result = queue.update()
    with lanes.lock(queue.folder, queue.key):
        now = int(time.time())
        offers = combine.load(combine.registry(queue), queue.key)
        result["offered"] = sorted(o["head"] for o in offers if o["issued"] <= now < o["expires"])
    if len(result["offered"]) >= 2:
        result["next"] = "delivery combine"
    import turns
    if lanes.plain(turns.path(queue)):
        with lanes.lock(queue.folder, queue.key):
            now = int(time.time())
            _, base = queue.revisions()
            live, _ = queue.current(base, now)
            rows = turns.reconcile(queue, live, now, base)
            if rows:
                result["tasks"] = len(rows)
                result["next"] = "turn status"
    return result


def command(root, a):
    cfg = ws.config(root)
    branch = cfg.get("delivery", a.branch or "main")
    ws.need(not a.branch or branch == a.branch, "Use the configured integration branch")
    if a.action in ("ready", "combine", "rebuild", "withdraw", "candidates"):
        import combine
        return combine.command(root, a, cfg, branch)
    ws.need(not (a.component or a.contract), "Declare scopes with delivery ready")
    if a.action == "reserve":
        from admission import frozen
        p, cfg = ws.plan(root, a.level)
        frozen(root, p, cfg, starting=True)
    if a.action == "status" and not a.include:
        return status(root, branch)
    return lanes.Queue(root, branch).update(a.action, a.include, before_reserve=available)


@contextmanager
def admission(root, cfg, active, testing=False):
    if "delivery" not in cfg or not (active or testing):
        yield None
        return
    folder = lanes.runner_state_dir(root, cfg)
    if testing:
        with lanes.heavy(folder=folder, root=root):
            yield None
        return
    queue = lanes.Queue(root, cfg["delivery"])
    pair = queue.reserve(before_reserve=available)
    with lanes.heavy(folder=folder, root=root) as elapsed:
        queue.check(pair)
        yield dict(head=pair[0], base=pair[1], ticket=pair[2], wait_seconds=elapsed)


def recheck(root, cfg, record, command):
    if "delivery" not in cfg:
        return
    item = record["delivery"]
    pair = item["head"], item["base"], item["ticket"]
    queue = lanes.Queue(root, cfg["delivery"])
    queue.check(pair, allow_promoted=command in ("verify", "release"))


def effort(spec, changed, reason, level, *, detail=None):
    from preflight import expand, impact
    if spec and detail is None:
        detail = impact(spec, changed)
    affected = set(detail["inputs"]) if spec else set()
    if spec and spec.get("selection") != "impact":
        expand(spec, affected)
    tiers = (spec or {}).get("tiers", {})
    tier = "critical"
    if reason == "mapped" and level != "release" and affected and not changed.intersection(spec["required"]):
        tier = max((tiers.get(k, "integration") for k in affected), key=list(BUDGETS).index)
        if len(affected) > 1 and tier != "critical":
            tier = "integration"
    return dict(tier=tier, areas=sorted(affected), target_seconds=BUDGETS[tier],
                diagnostic_only=True, changed_files=len(changed))


def elapsed(summary, seconds):
    target = summary["target_seconds"]
    return dict(elapsed_seconds=round(seconds, 3),
                next_step="inspect-slowest-stage-before-retry" if target and seconds > target
                else "check-counterexamples-and-batch-fixes")
