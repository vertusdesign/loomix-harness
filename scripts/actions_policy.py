"""Plan hosted diagnostics without starting jobs, reading credentials or granting authority."""


def units(value):
    if not (value.isascii() and value.isdecimal() and len(value) <= 12):
        raise ValueError("Use nonnegative whole allowance units")
    return int(value)


def register(sub):
    cmd = sub.add_parser("actions", allow_abbrev=False, help="Plan optional GitHub Actions without spending")
    cmd.add_argument("--visibility", choices=("unknown", "public", "private"), default="unknown")
    cmd.add_argument("--trigger", choices=("unknown", "none", "auto", "manual"), default="unknown")
    cmd.add_argument("--state", default="unavailable",
                     choices=("unavailable", "ready", "running", "unknown", "failed", "passed"))
    cmd.add_argument("--standard", action="store_true", help="Verified standard runners and no other charges")
    cmd.add_argument("--zero-budget", action="store_true", help="Verified provider-enforced zero overage")
    cmd.add_argument("--remaining", type=units, help="Free allowance net of other work")
    cmd.add_argument("--maximum", type=units, help="Conservative total bound in the same units")
    cmd.add_argument("--required", action="store_true", help="An external result is mandatory")
    cmd.add_argument("--editorial", action="store_true", help="Native policy confirmed prose only")
    cmd.add_argument("--equivalent", action="store_true", help="Exact local equivalent already verified")


def command(root, a):
    public = a.standard and a.visibility == "public"
    included = (a.standard and a.visibility == "private" and a.trigger == "manual"
                and a.zero_budget and a.maximum is not None and a.remaining is not None
                and 0 < a.maximum <= a.remaining)
    guard = "clear"
    if a.trigger == "unknown":
        guard = "inspect-triggers"
    elif a.trigger == "auto" and not public:
        guard = "prevent-dispatch"

    route = "local"
    if (a.state == "ready" and a.trigger in ("manual", "auto")
            and (a.required or not (a.editorial or a.equivalent))):
        if public:
            route = "standard-public"
        elif included:
            route = "manual-included"

    obligation = "optional"
    if a.required:
        obligation = "verify-evidence" if a.state == "passed" else "open"
    next_step = {"failed": "investigate", "running": "observe", "unknown": "reconcile",
                 "passed": "verify-evidence"}.get(a.state, "continue-local")
    if route != "local":
        next_step = "check-authority"
    return dict(route=route, next=next_step, sync_cost_guard=guard, obligation=obligation,
                native_checks=True, paid=False, network=False, admission=False)
