"""Loomix Harness project lifecycle. Use an isolated, trusted Python installation."""

import argparse
import json
import os
import shutil
import sys
from importlib import import_module
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from profiles import CATALOG, LEVELS, discover
from workspace import (
    CACHE,
    LOCK,
    VERSION,
    Stated,
    config,
    init,
    inventory,
    lease,
    need,
    plan,
    project_names,
    read,
    replace,
    save,
    view,
)

ACTIONS = "start status e1 i1 w1 pause resume raise-issue resolve archive".split()
CORE = (
    "inspect init plan audit doctor adapt upgrade rollback test qualify review seal "
    "verify release report checkpoint handoff design preflight timings"
).split() + ACTIONS
ATTENTION = ("patterns", "signals", "media-check", "render-audit", "ui-stress", "voice", "ads", "outreach", "business", "timeline", "bulk", "watch",
             "intake", "presence", "prose", "localization", "study", "impact", "capacity", "architecture",
             "assurance", "model-trials")
LOCAL = (*ATTENTION, "motion", "incremental", "outliers", "retention", "actions", "bills", "route", "system", "parallel", "coordinate", "performance")
MODULES = {
    "target": "targets",
    "patterns": "agent_patterns",
    "signals": "signals",
    "media-check": "media_check",
    "render-audit": "ui_review",
    "ui-stress": "ui_review",
    "voice": "voice",
    "ads": "ads",
    "outreach": "outreach",
    "lite": "lite",
    "business": "business",
    "motion": "motion",
    "incremental": "incremental",
    "retention": "retention",
    "outliers": "outliers",
    "timeline": "timeline",
    "actions": "actions_policy",
    "bills": "bills",
    "finish": "completion",
    "bulk": "bulk",
    "watch": "watch",
    "capacity": "capacity",
    "architecture": "architecture",
    "assurance": "assurance",
    "model-trials": "trials",
    "performance": "performance",
    "impact": "impact",
    "coordinate": "coordination",
    "admit": "admission",
    "calibrate": "calibration",
    "delivery": "delivery",
    "turn": "turns",
    "area": "workarea",
    "parallel": "parallel",
    "setup": "harness",
    "models": "harness",
    "host": "agents",
    "agents": "agents",
    "benchmark": "benchmark",
    "relay": "relay",
    "orca": "orca",
    "intake": "intake",
    "presence": "presence",
    "prose": "prose",
    "route": "routing",
    "system": "design_system",
    "localization": "localization",
    "study": "study",
}


def report(root, a):
    import flow
    from dashboard import render
    from gate import evidence

    data = dict(plan={}, audit={}, evidence={"status": "unverified"})
    try:
        if flow.active(root):
            data["workflow"] = flow.command(
                root, argparse.Namespace(command="status", level=a.level, brief=False)
            )
        p, cfg = plan(root, a.level)
        data["plan"] = p
        data["audit"] = dict(
            discovery=read(root, LOCK)["discovery"],
            tasks={k: CATALOG[k][1] for k in p["profiles"]},
            missing=p["missing"],
        )
        data["evidence"] = evidence(root, p, cfg, "verify")
    except (ValueError, KeyError, IndexError, TypeError, OSError, AttributeError) as exc:
        data["audit"]["reason"] = str(exc) if type(exc) is ValueError else "Check files and schema"
    save(root, CACHE + "report.json", data)
    replace(root, CACHE + "report.html", render(data).encode())
    return {"status": data["evidence"]["status"], "report": CACHE + "report.html"}


def sync(root, command, apply, github=None, branch=None):
    cfg = config(root)
    before = read(root, LOCK)
    now = view(project_names(inventory(root, False)))
    backup = CACHE + "previous.json"
    if command == "rollback":
        after = read(root, backup)
        need(after["paths"] == now["paths"], "Restore original source paths first")
    else:
        after = now
    diff = dict(command=command, previous=before, proposed=after, changed=before != after)
    import execution
    diff["execution"] = execution.setup(root, cfg, github, branch)
    removed = set(before["discovery"]["signals"]) - set(after["discovery"]["signals"]) - set(cfg["profiles"])
    diff.update(removed_profiles=sorted(removed), preserved=["project.json", "project rules", "adapters"])
    if apply and before != after:
        if command != "adapt":
            import flow
            need(not flow.active(root), "Finish the active task before changing engines")
        if command == "adapt":
            need(
                before["version"] == now["version"] and before["engine"] == now["engine"],
                "Use upgrade after reviewing the changed installation",
            )
        if command == "upgrade":
            need(not removed, "Review lost detections and retain needed profiles explicitly")
            save(root, backup, before)
        save(root, LOCK, after)
        diff["applied"] = True
    return diff


def execute(a):
    root = a.root.resolve(strict=True)
    need(root.is_dir(), "Select project root")
    cmd = a.command
    if cmd in MODULES:
        if ((cmd == "system" and (a.output or a.site) and not a.check) or
                (cmd == "motion" and a.output)) and (root / ".loom").exists():
            import relay
            with lease(root), relay.guard(root, a):
                plan(root)
                return import_module(MODULES[cmd]).command(root, a)
        return import_module(MODULES[cmd]).command(root, a)
    if cmd == "inspect":
        names = project_names(inventory(root, False))
        d = discover(names)
        ui = {"web", "macos", "ios", "wff", "android", "desktop", "mobile"} & set(d["signals"])
        return dict(
            files=len(names),
            **d,
            suggested_design=bool(ui)
            or any(n in names for n in ("DESIGN.md", ".design/memory/phases.md", "design.json")),
        )
    if cmd == "init":
        from harness import welcome
        import execution
        policy = dict(profile=a.execution)
        if a.github or a.branch:
            policy.update(github=a.github, branch=a.branch)
        result = init(root, a.profile, a.goal, a.level, policy)
        return dict(result, setup=welcome(), execution=execution.setup(root, config(root), a.github, a.branch))
    if cmd in ("adapt", "upgrade", "rollback"):
        return sync(root, cmd, a.apply, a.github, a.branch)
    if cmd in ACTIONS:
        import flow

        return flow.command(root, a)
    if cmd == "report":
        return report(root, a)
    if cmd == "design":
        from bridges import observe

        return observe(root, a)
    if cmd == "timings":
        from timing import history
        return {"attempts": history(root)[-a.last:]}
    if cmd == "preflight":
        import preflight
        files = {}
        p, cfg = plan(root, a.level, snapshot=files)
        return preflight.command(root, p, cfg, a, files)
    files = {} if cmd in ("test", "qualify") else None
    p, cfg = plan(root, "release" if cmd == "release" else a.level, snapshot=files,
                  report_omitted=cmd == "plan")
    if cmd in ("handoff", "checkpoint"):
        import flow

        if cmd == "handoff":
            return flow.handoff(root, p, cfg)
        return flow.checkpoint(root, p, cfg, a.candidate)
    if cmd == "plan":
        if a.brief:
            from routing import brief_plan

            return brief_plan(p)
        return p
    if cmd == "doctor":
        tools = sorted({t for k in p["profiles"] for t in CATALOG[k][2]})
        return dict(
            version=VERSION,
            host=sys.platform,
            python=sys.version.split()[0],
            found={t: bool(shutil.which(t)) for t in tools},
            missing=p["missing"],
        )
    if cmd == "audit":
        lock = read(root, LOCK)
        audit = dict(
            discovery=lock["discovery"],
            tasks={k: CATALOG[k][1] for k in p["profiles"]},
            missing=p["missing"],
            scope="Structure and declared checks only",
        )
        print(json.dumps(audit, ensure_ascii=False, indent=2))
        return None if not p["missing"] else False
    from gate import evidence, run

    if cmd in ("test", "qualify"):
        return run(root, p, cfg, a.trust, cmd == "qualify", reason=a.reason,
                   source=getattr(a, "reports_from", None), files=files)
    return evidence(
        root,
        p,
        cfg,
        cmd,
        getattr(a, "candidate", None),
        getattr(a, "reviewer", None),
        getattr(a, "finding", None),
        getattr(a, "role", None),
        getattr(a, "decision", "approve"),
    )


class Parser(argparse.ArgumentParser):
    def error(self, message):
        if any(arg in LOCAL for arg in sys.argv[1:]):
            message = "Check local command arguments with --help."
        super().error(message)


def _selection(argv):
    """Hint for registration only. Argparse still validates the original argv."""
    args = iter(argv)
    for arg in args:
        if arg in ("--root", "--session"):
            value = next(args, None)
            if value is None or value.startswith("-"):
                return None
        elif arg.startswith(("--root=", "--session=")):
            continue
        elif arg == "--version" or arg in MODULES or arg in CORE:
            return arg
        else:
            # Preserve full help, diagnostics and argparse's global abbreviations.
            return None
    return None


def _parser(selected):
    parser = Parser(description=__doc__)
    parser.add_argument("--version", action="version", version=VERSION)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--session", help="Current writer / reviewer session in shared mode")
    sub = parser.add_subparsers(dest="command", required=True)
    if selected is None:
        for module in dict.fromkeys(MODULES.values()):
            import_module(module).register(sub)
    elif selected in MODULES:
        import_module(MODULES[selected]).register(sub)
    for cmd in CORE:
        if selected is not None and cmd != selected:
            continue
        c = sub.add_parser(cmd)
        if cmd in ("status", "plan", "qualify", "test", "verify"):
            c.add_argument("--brief", action="store_true", help="Show the compact result")
        if cmd == "design":
            c.add_argument("--record", action="store_true")
            c.add_argument("--environment")
            c.add_argument("--observer")
        if cmd == "start":
            import flow

            c.add_argument("--task", required=True)
            c.add_argument("--mode", choices=flow.MODES, default="FULL")
            for flag in ("recipient", "design", "two-pass"):
                c.add_argument("--" + flag, action="store_true")
        if cmd in ("pause", "resume", "archive", "raise-issue", "resolve"):
            c.add_argument("--reason", required=True)
        if cmd == "archive":
            c.add_argument("--task", required=True)
            c.add_argument("--unresolved", action="store_true", help="Close without acceptance despite open findings")
        if cmd in ("raise-issue", "resolve"):
            c.add_argument("--issue", required=True)
        if cmd == "resolve":
            c.add_argument("--withdrawn-by", help="Independent reviewer who disproved the finding")
        if cmd == "raise-issue":
            c.add_argument("--severity", choices=["blocker", "major", "minor"], required=True)
            c.add_argument("--requirement", required=True)
        if cmd == "checkpoint":
            c.add_argument("--candidate", required=True)
        if cmd == "review":
            c.add_argument("--role", choices=["product", "technical"], default="product")
            c.add_argument("--decision", choices=("approve", "changes"), default="approve")
        if cmd == "init":
            c.add_argument("--profile", action="append", choices=sorted(CATALOG), default=[])
            import execution
            c.add_argument("--execution", choices=execution.PROFILES, default="local-first")
            c.add_argument("--goal", default="")
        if cmd in ("init", "adapt", "upgrade", "rollback"):
            c.add_argument("--github")
            c.add_argument("--branch")
        if cmd in ("adapt", "upgrade", "rollback"):
            c.add_argument("--apply", action="store_true")
        elif cmd not in ("inspect", "release"):
            c.add_argument("--level", choices=LEVELS)
        if cmd in ("test", "qualify", "preflight"):
            from timing import REASONS
            c.add_argument("--trust", required=cmd != "preflight")
            c.add_argument("--reason", choices=REASONS, default="auto")
        if cmd == "preflight":
            c.add_argument("--snapshot", action="store_true")
        if cmd in ("test", "qualify"):
            c.add_argument("--reports-from", type=Path)
        if cmd == "timings":
            c.add_argument("--last", type=int, choices=range(1, 51), default=5)
        if cmd == "review":
            for field in ("candidate", "reviewer", "finding"):
                c.add_argument("--" + field, required=True)
    return parser


def concise(result):
    """Project the completed result for display only. Gates always see full records."""
    result = dict(result)
    if "execution" in result:
        result["execution"] = concise(result["execution"])
    for field in ("cases", "proofs", "renders"):
        if field in result:
            items = result.pop(field)
            if field == "cases":
                result["case_counts"] = {name: len(v) for name, v in items.items()}
            elif field == "renders":
                result["view_counts"] = {name: len(v) for name, v in items.items()}
            else:
                result["proof_count"] = len(items)
    return result


def main():
    a = _parser(_selection(sys.argv[1:])).parse_args()
    try:
        need(__debug__, "Do not run with optimization")
        if a.command == "turn" and a.action == "wait":
            import turns
            result = turns.wait_on(a.root.resolve(strict=True), a, lease)
        elif (
            (a.command == "lite" and not (a.run or a.anchor is not None or a.advance
                                          or a.anchor_from is not None or a.approve is not None))
            or (a.command == "design" and not a.record)
            or a.command in ("setup", "models")
            or a.command in LOCAL
            or a.command
            in ("inspect", "init", "plan", "doctor", "audit", "agents", "host", "benchmark")
            or (a.command == "orca" and a.action == "probe")
            or (a.command in ("adapt", "upgrade", "rollback") and not a.apply)
        ):
            result = execute(a)
        else:
            import relay

            resolved = a.root.resolve(strict=True)
            from contextlib import nullcontext
            with lease(resolved):
                shared_plan = a.command == "relay" and a.action == "open"
                if a.command == "w1":
                    import flow
                    from workspace import read
                    shared_plan = "relay" in read(resolved, flow.TASK)
                if shared_plan:
                    from coordination import planning_guard
                    coordination_guard = planning_guard(resolved)
                else:
                    coordination_guard = nullcontext()
                with coordination_guard, relay.guard(resolved, a):
                    result = execute(a)
                    if a.command in ("start", "e1", "i1", "w1", "pause", "resume", "raise-issue",
                                     "resolve", "qualify", "review", "seal", "verify", "archive"):
                        from performance import observe

                        observe(resolved, a.command, a, result)
        if (a.command in ("plan", "status") or
                (a.command == "route" and getattr(a, "with_plan", False)) or
                (a.command == "route" and set(getattr(a, "intent", ())) &
                 {"change", "bulk", "feature", "debug", "ui", "team", "release", "resume", "switch", "onboard"})):
            from parallel import annotate

            result = annotate(a.root.resolve(strict=True), a, result)
        if result is False:
            return 1
        if result is not None:
            if getattr(a, "brief", False) and a.command in ("admit", "qualify", "test", "verify"):
                result = concise(result)
            if a.command == "route" or getattr(a, "brief", False):
                print(json.dumps(result, separators=(",", ":"), ensure_ascii=False))
            else:
                print(json.dumps(result, indent=2, ensure_ascii=False))
            if a.command in (*ATTENTION, "motion") and result.get("attention"):
                return 1
            if a.command == "lite" and result["status"] in ("failed", "missing", "escalate", "review"):
                return 1
            if a.command == "actions" and a.sync and not result["ready"]:
                return 1
            if a.command == "target" and result["status"] in ("incomplete", "failed", "blocked"):
                return 1
            if a.command in ("benchmark", "performance") and result.get("complete") is False:
                return 1
        return 0
    except KeyboardInterrupt:
        print("Loomix: Interrupted. Check status, then run the command again", file=sys.stderr)
        return 130
    except (
        ValueError,
        OSError,
        TypeError,
        AttributeError,
        KeyError,
        IndexError,
        RecursionError,
    ) as err:
        import lanes
        import worker
        known = type(err) is ValueError or isinstance(err, (worker.Pending, lanes.Denied, Stated))
        text = str(err) if known else "Check root, files, schema and evidence"
        if a.command in LOCAL and a.command != "system" and not isinstance(err, Stated):
            text = "Check local files, format, size and required parameters."
        if a.command == "route":
            text = (
                "Stop. Check the root, binding via plan, version and active task. "
                "For shared sessions check relay show and status --brief."
            )
        print("Loomix: " + text, file=sys.stderr)
        return 2


if __name__ == "__main__":
    os.umask(0o077)
    sys.stdout.reconfigure(encoding="utf8")
    sys.stderr.reconfigure(encoding="utf8")
    sys.exit(main())
