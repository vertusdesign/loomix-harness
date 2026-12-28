"""Pure decisions for trusted routing profiles. No service or executable discovery."""

import os
from pathlib import Path
import re
import time

from workspace import digest, need

MODES = ("economy", "balanced", "quality", "manual")
SKILLS = ("architecture", "implementation", "debugging", "algorithms", "tests", "review",
          "design", "visual", "research", "localization", "documentation", "long-context",
          "refactor", "security", "optimize", "data-architecture", "infrastructure", "capacity")
EFFORTS = ("default", "minimal", "low", "medium", "high", "xhigh", "max", "ultra")
FLOORS = {"routine": (50, "default"), "specialist": (70, "medium"), "critical": (85, "high")}
SPECIALTIES = {"architecture", "algorithms", "refactor", "optimize", "data-architecture",
               "infrastructure", "capacity"}
ROLES = ("worker", "planner", "advisor", "product", "technical")
SIGNALS = ("routine", "shared", "architecture", "concurrency", "recovery", "irreversible",
           "recurrence", "regression", "disagreement", "invariant", "mutation", "environment",
           "security", "refactor", "optimize", "data-architecture", "infrastructure", "capacity")
LIMITS = ("run_cents", "task_cents", "project_daily_cents", "user_daily_cents",
          "premium_per_task", "parallel_premium")
HOSTS = {
    "codex": ("CODEX_THREAD_ID", "CODEX_SESSION_ID", "CODEX_CI", "CODEX_APP_RUNTIME_CLI_PATH"),
    "claude": ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT"),
    "gemini": ("GEMINI_CLI",),
    "antigravity": ("ANTIGRAVITY_AGENT",),
    "opencode": ("OPENCODE",),
}
NATIVE = {"codex": "openai", "claude": "anthropic", "gemini": "google", "antigravity": "google"}
# Only adapters that support a per-launch model. Never guess the global default.
ORCA = {"codex", "claude", "antigravity", "cursor", "copilot", "grok", "muse", "pi"}
LABEL = re.compile(r"[a-z][a-z0-9_-]{0,47}")
MODEL = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:/+@-]{0,127}")


def number(n, ceiling=10**9):
    return type(n) is int and 0 <= n <= ceiling


def context(root, env=None):
    """Distinguish the enclosing host from an agent running inside it. Never infer from PATH."""
    env = os.environ if env is None else env
    clients = [k for k, flags in HOSTS.items() if any(env.get(f) for f in flags)]
    path = env.get("ORCA_WORKTREE_PATH")
    agent = clients[0] if len(clients) == 1 else None
    if path:
        try:
            if (not path.startswith(("\\\\", "//")) and Path(path).is_absolute() and Path(path).samefile(root)
                    and len(clients) <= 1):
                return "orca", agent
        except (ValueError, OSError):
            pass
        return "ambiguous", None
    if len(clients) > 1 or any(env.get(k) for k in ("ORCA_WORKSPACE_NAME", "ORCA_CLI_COMMAND")):
        return "ambiguous", None
    if agent:
        return agent, agent
    return "terminal", None


def native_match(client, row):
    if not client or row["agent"] != client:
        return False
    if client == "codex":
        # A provider label alone cannot make a foreign model available in a GPT session.
        name = row["model"].lower().removeprefix("openai/")
        return (row["provider"] == "openai" and "/" not in name
                and re.fullmatch(r"(?:gpt|codex|o[1-9])(?:[.-][a-z0-9._-]+)?", name) is not None)
    if client == "claude":
        name = row["model"].lower().removeprefix("anthropic/")
        return (row["provider"] == "anthropic" and
                re.fullmatch(r"claude[.-][a-z0-9._-]+|opus|sonnet|haiku|fable", name) is not None)
    return client in NATIVE and row["provider"] == NATIVE[client]


def validate(p, *, stored=False):
    need(type(p) is dict and set(p) == set(
        "version mode host transport executable sha256 permissions allow_cross_vendor allow_paid "
        "limits reserve_percent expires models".split()), "Check policy fields")
    need(type(p["version"]) is int and p["version"] == 1 and p["mode"] in MODES
         and p["host"] in (*HOSTS, "orca", "terminal") and p["transport"] in
         ("native", "launch", "orchestration", "gateway")
         and type(p["allow_cross_vendor"]) is bool and type(p["allow_paid"]) is bool
         and number(p["reserve_percent"], 100) and number(p["expires"], 10**11)
         and type(p["limits"]) is dict and set(p["limits"]) == set(LIMITS)
         and all(number(n) for n in p["limits"].values()), "Invalid policy or budget")
    method = p["transport"]
    if method == "native":
        need(p["executable"] == p["sha256"] == "" and p["permissions"] == "suggest",
             "Native selection is advisory only")
    else:
        need(p["host"] == ("terminal" if method == "gateway" else "orca")
             and type(p["executable"]) is str and Path(p["executable"]).is_absolute()
             and re.fullmatch("[a-f0-9]{64}", p["sha256"])
             and p["permissions"] == "restricted", "Confirm the isolated host and executable")
    need(method == "gateway" or not p["allow_paid"], "Paid runs need the capped gateway")
    need(type(p["models"]) is list and 1 <= len(p["models"]) <= 64, "Check the model registry")
    seen, pools = set(), {}
    for r in p["models"]:
        need(type(r) is dict and set(r) == set(
            "provider agent model effort available roles scores premium billing cents pool window "
            "units capacity".split()), "Invalid capability fields")
        need(all(LABEL.fullmatch(r[k]) for k in ("agent", "provider", "pool", "window"))
             and MODEL.fullmatch(r["model"]) and r["effort"] in EFFORTS
             and all(type(r[k]) is bool for k in ("available", "premium"))
             and type(r["roles"]) is list and r["roles"] and set(r["roles"]) <= set(ROLES)
             and type(r["scores"]) is dict and r["scores"] and set(r["scores"]) <= set(SKILLS)
             and all(number(n, 100) for n in r["scores"].values())
             and all(number(r[k]) for k in ("cents", "units", "capacity")) and r["units"] > 0,
             "Invalid model, role, skill or quota")
        need((r["billing"] in ("subscription", "local") and r["cents"] == 0)
             or (r["billing"] == "api" and r["cents"] > 0 and method == "gateway"),
             "Uncapped or ambiguous billing")
        if method in ("launch", "orchestration"):
            need(r["agent"] in ORCA, "Agent cannot confirm a per-launch model")
        if r["agent"] in NATIVE:
            if stored and r["agent"] == "claude" and r["provider"] == "anthropic" and not native_match("claude", r):
                # Preserve access to historical charges for aliases accepted in older v1 files.
                # This object is an in-memory projection, never written back.
                r["available"] = False
            else:
                need(native_match(r["agent"], r), "Provider does not match the client")
        key = identity(r)
        need(key not in seen, "Duplicate runtime model")
        seen.add(key)
        pool = r["pool"]
        pair = r["window"], r["capacity"]
        need(pools.setdefault(pool, pair) == pair, "Use one quota window and capacity per pool")
    return p


def identity(row):
    return digest([row[k].casefold() for k in ("provider", "agent", "model", "effort")])


def quota(policy, row):
    return dict(pool=digest([row["pool"], row["window"]]), units=row["units"],
                capacity=row["capacity"] * (100 - policy["reserve_percent"]) // 100)


def demand(role, skill, signals, failures=0, level="standard"):
    signals = set(signals)
    if "environment" in signals:
        return "repair-environment"
    if (level in ("critical", "release") or skill == "security" or "security" in signals or
            signals & {"concurrency", "recovery", "irreversible", "mutation", "invariant"}):
        return "critical"
    if (failures >= 2 or signals - {"routine"} or level == "strict"
            or skill in SPECIALTIES or role in ("technical", "product")):
        return "specialist"
    return "routine"


def choose(policy, host, client, installed, owner, role, skill, risk, excluded, usage, quality,
           outcomes=None, *, min_effort="default"):
    """Intersect runtime facts, consent, capability, quality and budget, in that order."""
    def stop(why):
        return dict(status="pending" if role != "worker" else "current", reason=why, risk=risk)

    if risk == "repair-environment":
        return stop("repair-environment")
    if not policy:
        return stop("current-session-only")
    if policy["host"] != host or host == "ambiguous":
        return stop("different-host")
    if policy["expires"] <= int(time.time()):
        return stop("expired-inventory")
    if role == "worker":
        return stop("keep-writer")
    native = policy["transport"] == "native"
    if ((not owner and not native) or (owner and (
            (client and client != owner["agent"])
            or NATIVE.get(owner["agent"], owner["provider"]) != owner["provider"]))):
        return stop("unconfirmed-coordinator")
    mode = policy["mode"]
    floor, effort = FLOORS[risk]
    required = max(EFFORTS.index(effort), EFFORTS.index(min_effort))
    candidates = []
    for r in policy["models"]:
        if not r["available"] or role not in r["roles"] or skill not in r["scores"]:
            continue
        # A previous policy may still say default. It proves no explicit level.
        if EFFORTS.index(r["effort"]) < required:
            continue
        if r["agent"] == "claude" and r["effort"] in ("minimal", "ultra"):
            continue
        if native:
            if not native_match(client, r):
                continue
        elif (r["provider"], r["agent"], r["model"], r["effort"]) not in installed:
            continue
        if r["provider"] in excluded or (not policy["allow_cross_vendor"]
                                        and owner and r["provider"] != owner["provider"]):
            continue
        if r["billing"] == "api" and not policy["allow_paid"]:
            continue
        if r["premium"] and (mode == "economy" or (risk == "routine" and mode == "balanced")):
            continue
        score = quality(r)
        if score < floor or not usage(r):
            continue
        cost = (r["cents"], r["premium"], r["units"])
        # Balanced favors the cheapest adequately skilled candidate on routine work.
        rank = (cost, -score) if mode == "economy" or (mode == "balanced" and risk == "routine") else (-score, cost)
        candidates.append((rank, identity(r), r, score))
    if not candidates:
        return stop("no-eligible-model")
    first = min(candidates)
    finalists = [item for item in candidates if item[0] == first[0]]
    extra = {}
    if len(finalists) > 1 and outcomes:
        samples = [(outcomes(item[2]), item) for item in finalists]
        if all(sample is not None for sample, _ in samples):
            metrics, first = min(samples)
            extra["tie_break"] = dict(defect_rate=metrics[0], retry_rate=metrics[1],
                                      median_settlement_seconds=metrics[2])
    _, _, best, score = first
    return dict(status="recommend" if native or mode == "manual" else "eligible",
                reason="capability-and-budget", risk=risk, score=score, choice=best, **extra)
