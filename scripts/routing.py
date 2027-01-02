"""Select reference material from explicit task facts. No execution or approval."""

from argparse import Namespace
import re

import workspace as ws
from profiles import LEVELS, discover
from workspace import need

# Never infer an instruction from prompts, file contents, samples or history.
TEXT = {"write", "proofread", "translate"}
BUILD = {"bulk", "change", "debug", "feature", "ui"}
# Related methods share a file, but only explicit intents select its sections.
FOCUSED = {
    "agent-patterns": ("patterns", "Choose a workflow"),
    "loop-check": ("patterns", "Recover a stalled task"),
    "review-synthesis": ("patterns", "Reconcile independent reports"),
    "skill-eval": ("patterns", "Compare skill behavior"),
    "docx": ("office", "Review a Word document"),
    "xlsx": ("office", "Reconcile an Excel workbook"),
    "pptx": ("office", "Inspect a PowerPoint deck"),
    "business-analysis": ("business", "Choose a business model"),
    "market-research": ("business", "Measure demand"),
    "competitive-analysis": ("business", "Compare alternatives"),
    "marketing-analytics": ("business", "Evaluate acquisition"),
    "financial-analysis": ("business", "Test profit and liquidity"),
    "pricing-analysis": ("business", "Test willingness to pay"),
    "business-experiment": ("business", "Test a business change"),
    "kpi-design": ("business", "Define and diagnose metrics"),
    "motion-design": ("motion", "Direct movement"),
    "figma-motion": ("motion", "Animate in Figma"),
    "interactive-presentation": ("motion", "Build an interactive presentation"),
    "motion-graphics": ("motion", "Animate graphics in code"),
    "narration-sync": ("motion", "Synchronize narration"),
    "video-render": ("motion", "Render and inspect delivery"),
    "content-intelligence": ("audience", "Compare performance"),
    "audience-retention": ("audience", "Read retention data"),
    "video-packaging": ("audience", "Package a video"),
    "channel-audit": ("audience", "Audit a channel"),
    "pricing": ("market", "Pricing and packaging"),
    "content-strategy": ("market", "Content strategy"),
    "social-post": ("market", "A post and its visual"),
    "seo-audit": ("market", "Search audit"),
    "ai-seo": ("market", "Answer visibility"),
    "challenge": ("decisions", "Challenge a plan"),
    "concise": ("decisions", "Short answers"),
    "council": ("decisions", "Compare independent assessments"),
    "experiment": ("decisions", "Run a bounded experiment"),
    "find-skills": ("decisions", "Find a missing capability"),
    "art-direction": ("direction", "Choose a visual language"),
    "canvas": ("direction", "Compose a static piece"),
    "web-review": ("direction", "Review a working website"),
    "video": ("video", "Review a recording"),
    "video-edit": ("video", "Plan and verify cuts"),
    "storyboard": ("video", "Develop a short scene"),
}
METHODS = {
    **{intent: (method,) for intent, (method, _) in FOCUSED.items()},
    "render-audit": ("render-audit",),
    "ui-stress": ("ui-stress",),
    "voice": ("voice",),
    "paid-ads": ("ads",),
    "outreach": ("outreach",),
    "browser": ("browser",),
    "bulk": ("bulk",),
    "watch": ("watch",),
    "architecture": ("architecture",),
    "security": ("security", "assurance"),
    "refactor": ("refactor", "assurance"),
    "optimize": ("optimize", "capacity", "assurance"),
    "capacity": ("capacity",),
    "assurance": ("assurance",),
    "infrastructure": ("infrastructure", "capacity"),
    "data-architecture": ("data-architecture", "architecture", "capacity"),
    "model-trials": ("model-trials",),
    "audit": ("engineering",),
    "debug": ("plan", "engineering"),
    "change": ("plan", "engineering"),
    "feature": ("plan", "engineering"),
    "ui": ("plan", "design", "product-design"),
    "visual": ("visual",),
    "research": ("research",),
    "recent-research": ("recent-research",),
    "cli-adapter": ("cli-adapter",),
    "media-check": ("media-check",),
    "ux-research": ("loom-ux", "research"),
    "ux-audit": ("loom-ux", "accessibility"),
    "design-audit": ("loom-ux", "visual", "design-system"),
    "service-design": ("loom-ux",),
    "accessibility": ("accessibility",),
    "design-system": ("design-system", "tokens"),
    "localization": ("localization",),
    "team": ("teams",),
    "preflight": ("preflight",),
    **{name: (name,) for name in ("admission", "combine", "delivery", "resources")},
    "onboard": ("bootstrap",),
    "presence": ("presence",),
    "intake": ("intake",),
    "benchmark": ("benchmark",),
    "performance": ("performance",),
    "impact": ("impact",),
    "release": ("release", "acceptance"),
    "handoff": ("handoff",),
    "switch": ("orca",),
    "transfer": ("transfer",),
    "tokens": ("tokens",),
    "yamleer": ("yamleer",),
    "agents": ("agents",),
    "models": ("models", "budgets"),
    "bridges": ("bridges",),
    "memory": ("memory",),
}
# Guides that can accompany a mapped edit. They add advice, never a check, an effect or a wider scope.
ADVICE = {"render-audit", "ui-stress", "accessibility", "visual", "proofread", "agent-patterns", "loop-check",
          "media-check", "write", "concise", "performance", "preflight"}
MAPPED = {"change", "debug", "ui", "feature", "localization", "translate"} | ADVICE
INTENTS = sorted(set(METHODS) | TEXT | {"consult", "resume"})
SCOPES = {"mechanical": "MICRO", "local": "FAST", "unknown": "FULL"}
ALL = {m for group in METHODS.values() for m in group} | {"workflow", "writing", "wff", "macos", "lite"}


def register(sub):
    from flow import RISKS

    parser = sub.add_parser("route", allow_abbrev=False, help="Choose methods by intent and risk")
    parser.add_argument("intent", choices=INTENTS, nargs="+")
    parser.add_argument("--scope", choices=sorted(SCOPES), default="unknown")
    parser.add_argument("--level", choices=LEVELS)
    parser.add_argument("--risk", action="append", choices=sorted(RISKS), default=[])
    parser.add_argument("--input", action="store_true", help="Approved local input is available")
    parser.add_argument("--explain", action="store_true", help="Explain selections and omissions")
    parser.add_argument("--read", action="store_true", help="Include relevant guidance")
    parser.add_argument("--with-plan", action="store_true", help="Include the current compact project plan")
    parser.add_argument("--reuse", help="Use new or the prior guide manifest from the same context")
    parser.add_argument("--known", help="Skip identical guide text already read in this session")


def brief_plan(p):
    """Only trim display, never the underlying plan, its gaps, or its binding."""
    result = {k: p[k] for k in ("candidate", "level", "profiles", "missing", "review")}
    if "components" in p:
        data = p["components"]
        result["components"] = dict(mode=data["mode"], count=len(data["components"]),
                                    fingerprint=data["fingerprint"], question=data["question"],
                                    affected_tests=data["affected_tests"])
    if "feedback" in p:
        result["feedback"] = p["feedback"]
    if "final_scope" in p:
        result["final_scope"] = {k: p["final_scope"][k] for k in ("mode", "reason", "tier")}
    if "targets" in p:
        result["targets"] = p["targets"]
    if "execution" in p:
        info = p["execution"]
        result["execution"] = dict(profile=info["profile"], remote=info["remote"],
                                   review_triggers=len(info["review_triggers"]))
    if "documentation" in p:
        result["documentation_pending"] = len(p["documentation"]["pending"])
    if "engineering" in p:
        result["engineering"] = p["engineering"]
    result["counts"] = {k: len(p[k]) for k in ("checks", "models", "obligations", "artifacts")}
    if "task" in p:
        result["task"] = {k: p["task"][k] for k in ("id", "mode", "reviewers", "two_pass", "rules_changed", "before_start")
                          if k in p["task"]}
    return result


def _guides(use, intents, active, sensitive, supplied):
    """Select complete named sections, not arbitrary token truncations."""
    sections = {}
    for intent in intents & FOCUSED.keys():
        method, title = FOCUSED[intent]
        sections.setdefault(method, set()).add(title)
    for intent, extra in (("pricing-analysis", "pricing"), ("business-experiment", "experiment")):
        if intent in intents and "business" in use:
            method, title = FOCUSED[extra]
            sections.setdefault(method, set()).add(title)
    if "admission" in use and "admission" not in intents:
        sections["admission"] = {"Finish one change", "When work stops"}
    if "workflow" in use:
        state = active.get("state")
        if state in {"PRE_REVIEW", "CHANGES_REQUESTED", "REOPEN", "DUAL_REVIEW", "REVIEWED", "READY"}:
            sections["workflow"] = {"Acceptance and handoff"}
        elif state in {"PLAN_APPROVED", "IMPLEMENTING"}:
            sections["workflow"] = {"Implementation and two passes", "Acceptance and handoff"}
        else:
            sections["workflow"] = {"First steps"}
    if "orca" in use:
        sections["orca"] = {"Resume a task"}
        if "switch" in intents and active.get("state") not in {"STALE", "BLOCKED"}:
            sections["orca"].add("Switch models in the same worktree")
    if "product-design" in use:
        sections["product-design"] = {"Visual references", "Limits"}
    if "design-system" in use and "design-system" not in intents:
        sections["design-system"] = set()
    if "localization" in use and "localization" not in intents:
        sections["localization"] = {"Choose the local wording"} if "translate" in intents else set()
    if "writing" in use:
        sections["writing"] = {"Edit for the reader, then verify meaning"}
        if intents & {"write", "social-post"}:
            sections["writing"].update({"Explain a problem", "Preserve a voice"})
        if supplied:
            sections["writing"].add("Optional local review")
    if not sensitive:
        sections["engineering"] = set()
    out = {}
    for key in use:
        need(key in ALL, "Unknown guide")
        path = "skills/loom-ux/SKILL.md" if key == "loom-ux" else f"references/{key}.md"
        text = ws.safe(ws.HOME, path).read_text(encoding="utf-8-sig")
        if key in sections:
            parts = text.split("\n## ")
            by_title = {part.split("\n", 1)[0]: part for part in parts[1:]}
            need(sections[key] <= by_title.keys(), "Review guide headings")
            intro = parts[0].splitlines()[0] if key in ("workflow", "orca") else parts[0]
            text = "\n## ".join(
                [intro] + [part for title, part in by_title.items() if title in sections[key]]
            )
        out[key] = text.strip()
    return out


def _select(a, d, cfg, active, bound, local=None):
    intents = set(a.intent)
    need("resume" not in intents or active, "No active task")
    requested = "release" if "release" in intents else a.level
    profiles, level, checks = ws.policy(d, cfg, requested)
    risks = set(a.risk) | set(active.get("risks", []))
    if "bulk" in intents:
        risks.add("data")
    building = bool(intents & BUILD)
    elevated = LEVELS.index(level) >= LEVELS.index("strict")
    structural = bool(risks or "feature" in intents or "release" in intents)
    hints = set(d.get("hints", []))
    shared_effects = hints & {"browser", "sqlite", "telegram"}
    reasons = {}
    tools = []

    def add(method, why):
        reasons.setdefault(method, []).append(why)

    mode, why = "CONSULT", "read-only"
    if building or structural:
        mode, why = SCOPES[a.scope], a.scope
        if structural or elevated or shared_effects:
            mode = "FULL"
            why = "risk" if structural else "level" if elevated else "review-hints"
        elif mode == "MICRO" and ("debug" in intents or len(intents & BUILD) > 1):
            mode, why = "FAST", "non-mechanical"
    elif intents & (TEXT | {"social-post", "outreach"}):
        mode, why = "EDITORIAL", "text"
    if active:
        # A session switch is never a new decision about the size of the task.
        modes = ("CONSULT", "EDITORIAL", "MICRO", "FAST", "FULL")
        if elevated or shared_effects:
            mode, why = "FULL", "level" if elevated else "review-hints"
        if modes.index(active["mode"]) >= modes.index(mode):
            mode, why = active["mode"], "active"
    shared = active.get("relay")
    stopped = active.get("state") in ("BLOCKED", "STALE")
    if shared:
        add("orca", "shared-session")
    assessment = None
    if not stopped:
        for intent in dict.fromkeys(a.intent):
            for method in ("writing",) if intent in TEXT else METHODS.get(intent, ()):
                add(method, intent)
        if "pricing-analysis" in intents:
            add("market", "pricing-analysis")
        if "business-experiment" in intents:
            add("decisions", "business-experiment")
        if "social-post" in intents:
            add("writing", "published-copy")
        if intents & {"translate"} or "localization" in profiles and "ui" in intents:
            add("localization", "translated-interface")
        if "ui" in intents:
            add("design-system", "reuse-before-creation")
        if a.input:
            if "find-skills" in intents:
                add("intake", "supplied-package")
            if intents & {"seo-audit", "ai-seo"}:
                add("presence", "public-snapshot")
            tools.extend(k for k in ("render-audit", "ui-stress", "voice", "ads", "outreach") if k in reasons)
            tools.extend(k for k in ("bulk", "watch", "intake", "presence") if k in reasons)
            for request, tool in (("recent-research", "signals"), ("media-check", "media-check"),
                                  ("content-intelligence", "outliers"),
                                  ("audience-retention", "retention"),
                                  ("video-packaging", "timeline")):
                if request in intents:
                    tools.append(tool)
            if "patterns" in reasons:
                tools.append("patterns")
            if "motion" in reasons:
                tools.append("motion")
            if "business" in reasons:
                tools.append("business")
            if intents & {"pricing", "pricing-analysis"}:
                tools.append("bills")
            if intents & {"ux-research", "ux-audit", "service-design", "design-audit",
                          "market-research", "competitive-analysis", "business-experiment"}:
                tools.append("study")
            if intents & {"localization", "translate"}:
                tools.append("localization")
            if "design-system" in intents:
                tools.append("system")
            if "impact" in intents:
                tools.append("impact")
            if "writing" in reasons:
                tools.append("prose")
        research = bool({"business", "ads", "recent-research"} & reasons.keys())
        if research or intents & (BUILD | {"research", "architecture", "refactor", "security", "audit",
                                "optimize", "infrastructure", "data-architecture", "capacity",
                                "release", "resume", "models", "switch"}) or active or risks:
            from escalation import assess
            assessment = assess(skill="research" if research else None,
                                level=level, profiles=profiles, risks=risks, intents=intents,
                                prior=active.get("escalation"), engineering=cfg.get("engineering", {}))
            if assessment["risk"] in ("specialist", "critical") and (active or building):
                mode, why = "FULL", "specialist"
            if "permission" in risks or "destructive" in profiles and building:
                add("security", "access-boundary")
            if "data" in risks or "migration" in profiles and "feature" in intents:
                add("data-architecture", "data-contract")
            if "feature" in intents:
                add("architecture", "design-decision")
            domains = {assessment["skill"], *assessment["required_skills"], *reasons}
            if active or building:
                for key in sorted(cfg.get("engineering", {})):
                    if key in METHODS:
                        add(key, "mandatory-contract")
            evidence = set(assessment["reasons"])
            for signal, method in (("scope-access", "security"), ("scope-data", "data-architecture"),
                                   ("scope-migration", "data-architecture"),
                                   ("protected-data", "data-architecture"),
                                   ("scope-infrastructure", "infrastructure")):
                if signal in evidence:
                    domains.add(method)
            for domain in ("security", "data-architecture", "infrastructure",
                           "refactor", "optimize", "capacity", "architecture"):
                if domain in domains and (active or building or risks):
                    for guide in METHODS[domain]:
                        if guide not in reasons:
                            add(guide, "scope-evidence")
        if a.input:
            tools.extend(key for key in ("architecture", "assurance", "capacity", "model-trials")
                         if key in reasons)
        if active.get("state") in {"PRE_REVIEW", "CHANGES_REQUESTED", "REOPEN", "IMPLEMENTING"}:
            add("admission", "active-gate")
            add("plan", "check-before-repeating")
        if active.get("design"):
            add("design", "active-design")
            add("product-design", "active-design")
        if active.get("recipient"):
            add("handoff", "recipient")
        if active.get("two_pass"):
            add("acceptance", "two-pass")
        if building or intents & {"visual", "release", "audit", "resume", "localization",
                                  "translate", "ux-audit", "design-audit", "accessibility", "design-system"}:
            for platform in ("wff", "macos"):
                if platform in profiles:
                    add(platform, "profile")
        if risks or ((building or active) and (elevated or shared_effects)):
            add("engineering", "risk")
        if building or structural or active:
            add("acceptance", "project-gates")
        if mode in SCOPES.values() and (bound or active):
            add("workflow", mode)
    elif not shared or active.get("state") == "STALE":
        add("workflow", "restore-gates")
    if local and local["tier"] in ("lite", "standard", "clean"):
        mode, why = ("PREVIEW" if local["tier"] == "clean" else local["tier"].upper()), "local-diff"
        for key in ("engineering", "acceptance", "workflow", "plan", "architecture", "macos", "wff"):
            reasons.pop(key, None)
        add("lite", why)
    result = dict(mode=mode, level=level, profiles=profiles, use=list(reasons), tools=tools)
    if local:
        result["local"] = local
        if local["tier"] == "full":
            result["mode"] = mode = "FULL"
            why = "local-escalation"
            if a.scope != "unknown":
                result["scope_ignored"] = "The local preview found a reason for FULL: " + local["reasons"][0]
    if assessment:
        result["escalation"] = assessment
    if hints:
        result["hints"] = sorted(hints)
    if active:
        result["status"] = active
        if mode != active["mode"] or risks - set(active["risks"]):
            result["rescope"] = True
    if a.explain:
        result["explain"] = dict(
            reasons=reasons,
            skipped=sorted(ALL - reasons.keys()),
            obligations=checks,
            mode_reason=why,
            scope=a.scope,
            risks=sorted(risks),
            floor=cfg["floor"],
            bound=bound,
            declared=sorted(set(cfg["profiles"])),
            discovered=sorted(d["signals"]),
            models=bool(cfg["models"]),
            input=a.input,
        )
    if a.read:
        result["guides"] = _guides(
            reasons,
            intents,
            active,
            elevated or risks or shared_effects or "audit" in intents,
            a.input,
        )
        if result["guides"] and not stopped:
            # Recompute the route and session every time. Only prose may be omitted.
            token = ws.digest([ws.VERSION, getattr(a, "session", None), sorted(intents), sorted(risks),
                               a.input, a.scope, result])
            result["guide_key"] = token
            if getattr(a, "known", None) == token:
                del result["guides"]
                result["guides_unchanged"] = True
            elif getattr(a, "reuse", None):
                import base64
                context = [ws.VERSION, str(a.root.resolve()), getattr(a, "session", None),
                           level, profiles, sorted(risks), mode, active.get("task", active.get("id"))]
                prior = set(re.findall(".{22}", a.reuse[1:]))
                current = {}
                for key, guide in result["guides"].items():
                    raw = bytes.fromhex(ws.digest([context, key, guide]))[:16]
                    current[key] = base64.urlsafe_b64encode(raw).decode().strip("=")
                result["reused_guides"] = [k for k, value in current.items() if value in prior]
                result["reuse_key"] = "m" + "".join(current.values())
                for key in result["reused_guides"]:
                    del result["guides"][key]
    return result


def command(root, a):
    from flow import active, command as workflow

    if getattr(a, "reuse", None) is not None:
        need(a.read and not a.known and (a.reuse == "new" or re.fullmatch(
            r"m(?:[a-zA-Z0-9_-]{22}){1,128}", a.reuse)), "Use one context manifest with --read")
    if getattr(a, "known", None) is not None:
        need(a.read and re.fullmatch("[a-f0-9]{64}", a.known), "Use a previous guide key with --read")
    if not ws.safe(root, ".loom").exists():
        need(not getattr(a, "with_plan", False), "A combined plan requires a project binding")
        # A standalone editorial or material review needs no directory traversal.
        d = (
            discover(ws.inventory(root, False))
            if set(a.intent) & (BUILD | {"onboard", "audit", "visual", "release"})
            else {"signals": {}}
        )
        return _select(a, d, ws.DEFAULT, {}, False)

    route_view = []

    def compact(p, cfg, files):
        from preflight import feedback
        return dict(brief_plan(p), feedback=feedback(root, p, cfg, files))

    def outside(result, cfg, now):
        extra = sorted(set(a.intent) - MAPPED)
        if extra and not now and "lite" in cfg and set(a.intent) & BUILD:
            result["local_skipped"] = "Local checks cannot accompany: " + ", ".join(extra)
        return result

    def project(now):
        if (not now and set(a.intent) & BUILD and set(a.intent) <= MAPPED
                and not a.risk and not a.level):
            policy = ws.read(root, ws.CONFIG)
            if type(policy) is dict and "lite" in policy:
                cfg = ws.config(root)
                import lite
                exclusions = set()
                files = ws.inventory(root, exclusions=exclusions)
                current = ws.view(ws.project_names(files))
                lock = ws.read(root, ws.LOCK)
                if not ws.compatible(lock, current):
                    raise ws.Named(ws._drift(root, lock, current))
                if not ws.has_notice(ws.safe(root, ws.binding(root)).read_bytes()):
                    raise ws.Named("Restore the Loomix notice in " + ws.binding(root))
                try:
                    local = lite.preview(root, cfg, files=files, exclusions=exclusions, current=current)
                except lite.Conflict as error:  # Whoever resolves it needs the route and its guides.
                    local = dict(status="escalate", tier="full", reasons=[str(error)], checks=[], release_evidence=False,
                                 next="Resolve the conflict and finish the merge, then repeat this route")
                result = _select(a, current["discovery"], cfg, now, True, local)
                if getattr(a, "with_plan", False):
                    plan, _ = ws._plan(root, None, files, cfg, current=current, exclusions=exclusions)
                    result["plan"] = compact(plan, cfg, files)
                return result
        if (getattr(a, "with_plan", False)
                and now.get("state") not in ("STALE", "BLOCKED") and not now.get("paused")):
            lock = ws.read(root, ws.LOCK)
            if route_view:
                p, cfg, original, files = route_view[0]
                policy = getattr(cfg, "original", cfg)
                need(lock == original and policy == ws.read(root, ws.CONFIG), "Binding changed during routing")
            else:
                files = {}
                p, cfg = ws.plan(root, "release" if "release" in a.intent else a.level, snapshot=files)
            need(ws.read(root, ws.LOCK) == lock, "Binding changed during routing")
            result = outside(_select(a, lock["discovery"], cfg, now, True), cfg, now)
            result["plan"] = compact(p, cfg, files)
            return result
        files = ws.inventory(root, False)
        cfg = ws.config(root, files)
        lock = ws.read(root, ws.LOCK)
        current = ws.view(ws.project_names(files))
        if not ws.compatible(lock, current):
            raise ws.Named(ws._drift(root, lock, current))
        if not ws.has_notice(ws.safe(root, ws.binding(root)).read_bytes()):
            raise ws.Named("Restore the Loomix notice in " + ws.binding(root))
        return outside(_select(a, current["discovery"], cfg, now, True), cfg, now)

    if not active(root):
        need(not ws.safe(root, ws.CACHE + "relay.json").exists(), "Restore shared task")
        return project({})

    import relay

    request = Namespace(
        command="status",
        route_view=route_view,
        session=a.session,
        brief=True,
        level="release" if "release" in a.intent else a.level,
    )
    def answer():
        status = workflow(root, request)
        if status.get("relay", {}).get("unknown_count"):
            # Reconcile the launch first, even when the checkout cannot be scanned.
            out = dict(
                mode=status["mode"], level=None, profiles=[], status=status, use=["orca"], tools=[]
            )
            if a.explain:
                out["explain"] = dict(
                    reasons={"orca": ["unknown-launch"]},
                    skipped=sorted(ALL - {"orca"}),
                    obligations=None,
                )
            if a.read:
                out["guides"] = _guides(out["use"], set(a.intent), status, True, False)
            return out
        return project(status)

    try:
        with ws.lease(root), relay.guard(root, request):
            return answer()
    except ws.Busy:
        # A long check holds the project. Answer from the files, and say that they can still change.
        with relay.guard(root, request, watch=True):
            return dict(answer(), busy=True)
