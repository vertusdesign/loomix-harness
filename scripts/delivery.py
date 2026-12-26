"""Plan feedback independently of release evidence and serialize competing admissions."""

from contextlib import contextmanager, nullcontext

import lanes
import workspace as ws

BUDGETS = {"editorial": 180, "visual": 300, "module": 600, "integration": 900, "critical": None}


def register(sub):
    parser = sub.add_parser("delivery", allow_abbrev=False, help="Coordinate one integration branch")
    parser.add_argument("action", choices=("status", "reserve", "cancel"))
    parser.add_argument("--branch", default=None)
    parser.add_argument("--include", action="append", default=[])


def command(root, a):
    cfg = ws.config(root)
    branch = cfg.get("delivery", a.branch or "main")
    ws.need(not a.branch or branch == a.branch, "Use the configured integration branch")
    if a.action == "reserve":
        ws.plan(root)
    return lanes.Queue(root, branch).update(a.action, a.include)


@contextmanager
def admission(root, cfg, active, testing=False):
    if testing and "delivery" in cfg:
        with lanes.heavy():
            yield None
        return
    if not active or "delivery" not in cfg:
        yield None
        return
    queue = lanes.Queue(root, cfg["delivery"])
    pair = queue.reserve()
    with lanes.heavy() as elapsed:
        queue.check(pair)
        yield dict(head=pair[0], base=pair[1], ticket=pair[2], wait_seconds=elapsed)


def recheck(root, cfg, record, command):
    if "delivery" not in cfg:
        return
    item = record["delivery"]
    pair = item["head"], item["base"], item["ticket"]
    queue = lanes.Queue(root, cfg["delivery"])
    if command in ("verify", "release") and queue.revisions() == (pair[0], pair[0]):
        return
    queue.check(pair)


def effort(spec, changed, reason, level):
    from preflight import owners, expand
    affected = owners(spec, changed) if spec else set()
    if spec:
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
                else "review-diff-before-qualification")
