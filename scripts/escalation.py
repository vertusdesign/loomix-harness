"""Offline capability floors from scoped evidence. No model catalog, RPC or launch authority."""

from pathlib import PurePosixPath
import re

import model_policy as mp
from profiles import INERT


# Only path segments and structured identifiers in the current work package.
# A name can require more scrutiny. It is never a command, permission or price.
BOUNDARIES = (
    ("access", "security", "critical",
     "auth authn authz authentication authorization oauth oauth2 jwt credentials credential "
     "permissions permission rbac acl security secrets password passwords login"),
    ("migration", "data-architecture", "critical", "migration migrations migrate destructive"),
    ("recovery", "architecture", "critical",
     "recovery rollback restore idempotency reconciliation concurrency mutex semaphore"),
    ("external-effect", "architecture", "critical", "payout payments payment billing delivery"),
    ("data", "data-architecture", "specialist", "schema sql sqlite database persistence etl"),
    ("infrastructure", "infrastructure", "specialist",
     "terraform tf k8s kubernetes dockerfile deployment deploy infrastructure"),
    ("interface", "architecture", "specialist", "openapi graphql contracts protocol"),
)


def _scope(task, changed, raise_to):
    packages = task.get("packages", [])
    paths = set(changed)
    components, contracts = set(), set()
    for item in packages:
        paths.update(item["paths"])
        components.update(item["components"])
        contracts.update(item.get("contracts", []))
    runtime = {p for p in paths if PurePosixPath(p).suffix.lower() not in {".md", ".rst", ".txt"}}
    if len(packages) > 1 or len(components) > 1 or contracts:
        raise_to("specialist", "shared-contract", "architecture")
    if len(runtime) >= 6 or len({PurePosixPath(p).parent for p in runtime}) >= 3:
        raise_to("specialist", "wide-change", "architecture")
    if len(task.get("requirements", [])) >= 5:
        raise_to("specialist", "many-requirements")
    if len({r["source"] for r in task.get("requirements", []) if r.get("source")}) >= 3:
        raise_to("specialist", "multiple-sources", "research")
    if task.get("recipient") or task.get("two_pass"):
        raise_to("specialist", "multiple-stages")
    words = set()
    # A renamed button in payment.strings needs a proofreader, not an architect of payments.
    named = {p for p in runtime if PurePosixPath(p).suffix.lower() not in INERT}
    for name in named | components | contracts:
        # Handle both camelCase and names such as OAuthMiddleware.
        for piece in re.split(r"[^a-zA-Z0-9]+", name):
            words.add(piece.lower())
            words.update(s.lower() for s in re.split(r"(?<=[a-z0-9])(?=[A-Z])", piece))
    for reason, skill, risk, tokens in BOUNDARIES:
        if words.intersection(tokens.split()):
            raise_to(risk, "scope-" + reason, skill)


def research_summary(root, name):
    """Count cited origins, not documents. Keep all free text and IDs local."""
    from intake import read_local
    import study
    from workspace import parse
    data = parse(read_local(root, name, 1024 * 1024).decode("utf-8-sig"))
    report = study.check(data)
    cited = {key for f in data["findings"] for key in f["support"] + f["contrary"]}
    units = {s["unit"].casefold() for s in data["sources"] if s["id"] in cited}
    gaps = {"no-findings", "unsupported-claim", "unresolved-source", "single-origin",
            "unvalidated-hypothesis", "state-limits"}
    return dict(cited_origins=len(units),
                contrary_findings=sum(bool(f["contrary"]) for f in data["findings"]),
                coverage_gaps=sum(item["code"] in gaps for item in report["flags"]))


def _streak(root, task, e1, candidate):
    import timing
    key = timing.task_key(dict(id=task.get("id"), E1=e1))
    runs = set()
    interrupted = False
    for item in reversed(timing.history(root)):
        if "task_key" in item:
            if item["task_key"] != key:
                break
        elif item["candidate"] != candidate:
            # Older records don't identify a task independently of its exact candidate.
            break
        if item["status"] == "running" or (
                item["status"] == "failed" and item["reason"] == "environment"):
            interrupted |= not runs
            continue
        if item["status"] != "failed":
            break
        runs.add(item["run"])
        if len(runs) >= 3:
            break
    return len(runs), interrupted


def assess(*, level="standard", profiles=(), risks=(), intents=(), task=None, changed=(), issues=None,
           root=None, e1=None, candidate=None, prior=None, role="advisor", skill=None, signals=(),
           min_effort="default", research=None, engineering=()):
    """Combine facts monotonically. A repair blocks action without erasing the underlying risk."""
    prior = prior or {}
    task = task or {}
    reasons = set(prior.get("reasons", ()))
    areas = set(prior.get("required_skills", ()))
    risk = prior.get("risk", "routine")
    domain = prior.get("skill") if risk != "routine" else None
    signals = set(signals)
    repair = "environment" in signals or prior.get("next") == "repair-environment"
    flags = set(risks) | set(task.get("risks", ()))
    profiles, intents = set(profiles), set(intents)

    def raise_to(floor, reason, area=None):
        nonlocal risk, domain
        reasons.add(reason)
        if area:
            areas.add(area)
        if area and (not domain or domain in {"implementation", "review"} or area == "security"
                     or mp.FLOORS[floor][0] > mp.FLOORS[risk][0]):
            domain = area
        if mp.FLOORS[floor][0] > mp.FLOORS[risk][0]:
            risk = floor

    _scope(task, changed, raise_to)
    for key, area in (("assurance", "security"), ("capacity", "capacity"), ("architecture", "architecture")):
        if key in engineering:
            raise_to("critical" if key == "assurance" else "specialist", "bound-" + key, area)
    if "permission" in flags:
        raise_to("critical", "permission", "security")
    if "data" in flags or "migration" in profiles:
        raise_to("critical", "protected-data", "data-architecture")
    if flags - {"permission", "data"}:
        raise_to("specialist", "task-risk", "architecture")
    if profiles & {"delivery", "payments", "destructive"}:
        raise_to("critical", "external-effect", "architecture")
    if level in ("critical", "release") or "release" in intents:
        raise_to("critical", "critical-level")
    elif level == "strict":
        raise_to("specialist", "strict-level")
    if "feature" in intents:
        raise_to("specialist", "feature", "architecture")
    if role in ("product", "technical"):
        raise_to("specialist", "independent-review")
    for issue in (issues or {}).values():
        if issue["status"] != "resolved":
            blocker = issue["severity"] == "blocker"
            raise_to("critical" if blocker else "specialist", "blocker" if blocker else "open-finding")
    if root and task:
        try:
            count, environment = _streak(root, task, e1, candidate)
            repair |= environment
            if count >= 2:
                raise_to("critical" if count >= 3 else "specialist",
                         "repeated-failure" if count == 2 else "persistent-failure", "debugging")
        except (OSError, ValueError):
            # Preserve status and the operator's recovery path, but never launch on unknown history.
            reasons.add("check-timings")
            repair = True

    if research is not None:
        if research["cited_origins"] >= 3:
            raise_to("specialist", "research-synthesis", "research")
        if research["coverage_gaps"]:
            raise_to("specialist", "research-gaps", "research")
        if research["contrary_findings"]:
            raise_to("critical", "research-disagreement", "research")
        domain = domain or "research"
        areas.add("research")
    for area in sorted((intents | signals | {skill}) & (mp.SPECIALTIES | {"security"})):
        raise_to(mp.demand(role, area, []), area, area)
    for signal in sorted(signals - {"routine", "environment"}):
        raise_to(mp.demand(role, skill, [signal]), signal)
    if repair:
        reasons.add("environment")
    selected = domain or skill or ("review" if role in ("technical", "product") else "implementation")
    # A broad scope may require two different experts. Keep the strongest floor for both.
    if skill in areas:
        selected = skill
    score, effort = mp.FLOORS[risk]
    effort = max(effort, prior.get("min_effort", "default"), min_effort, key=mp.EFFORTS.index)
    step = "repair-environment" if repair else "current-session" if risk == "routine" else "specialist"
    result = dict(risk=risk, skill=selected, min_score=score, min_effort=effort,
                  reasons=sorted(reasons), next=step, required_skills=sorted(areas))
    if research is not None:
        result["research"] = research
    return result
