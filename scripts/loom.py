"""Loomix Harness project lifecycle. Use an isolated, trusted Python installation."""

import argparse
import json
import os
import re
import shutil
import sys
from importlib import import_module
from pathlib import Path

if __name__ == "__main__":
    sys.dont_write_bytecode = True  # As in loomix.py, before the first import from this folder.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from profiles import CATALOG, LEVELS, discover
from workspace import (
    CACHE,
    LOCK,
    VERSION,
    Busy,
    Named,
    Stated,
    compatible,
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
    told,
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
LOCAL = (*ATTENTION, "components", "need", "motion", "incremental", "outliers", "retention", "actions", "bills", "route", "system", "parallel", "coordinate", "performance")
MODULES = {
    "components": "components",
    "need": "necessity",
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
        data["audit"]["reason"] = str(exc) if told(exc) else "Check files and schema"
    save(root, CACHE + "report.json", data)
    replace(root, CACHE + "report.html", render(data).encode())
    return {"status": data["evidence"]["status"], "report": CACHE + "report.html"}


def sync(root, command, apply, github=None, branch=None):
    cfg = config(root)
    before = read(root, LOCK)
    now = view(project_names(inventory(root, False)))
    backup = CACHE + "previous.json"
    if command == "rollback":
        need((root / backup).is_file(), "Nothing to roll back. This folder has no record of an earlier upgrade")
        after = read(root, backup)
        same = dict(now, version=after["version"], engine=after["engine"])
        need(after["paths"] == now["paths"] or compatible(after, same), "Restore original source paths first")
    else:
        after = now
    diff = dict(command=command, previous=before, proposed=after, changed=before != after)
    if "components" in cfg:
        import components
        diff["components"] = components.describe(root, cfg, inventory(root, False))
    import execution
    diff["execution"] = execution.setup(root, cfg, github, branch)
    removed = set(before["discovery"]["signals"]) - set(after["discovery"]["signals"]) - set(cfg["profiles"])
    diff.update(removed_profiles=sorted(removed), preserved=["project.json", "project rules", "adapters"])
    if apply and before != after:
        if command != "adapt":
            import flow
            # A local task repeats its facts and reviews with the new version. Other sessions must close a shared one.
            need(not flow.active(root) or "relay" not in read(root, flow.TASK),
                 "Close the shared task with relay close before changing engines")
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
                if cmd == "system":  # A motion output is a new file. An earlier one must not block the next.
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
        import components
        files = inventory(root, False)
        cfg = config(root, files)
        return dict(result, setup=welcome(), execution=execution.setup(root, cfg, a.github, a.branch),
                    components=components.describe(root, cfg, files))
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
                  report_omitted=cmd == "plan", report_feedback=cmd == "plan")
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
            # Many systems install only the name python3.
            found={t: bool(shutil.which(t) or (t == "python" and shutil.which("python3"))) for t in tools},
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
        late = [arg.partition("=")[0] for arg in message.partition(":")[2].split()]
        late = [arg for arg in ("--root", "--session") if arg in late]
        if message.startswith("unrecognized arguments") and late:
            message = "Put " + " and ".join(late) + " before the command"
        elif any(arg in LOCAL for arg in sys.argv[1:]):
            # Values can be private. Name only options that this program defines itself.
            named = re.match(r"argument ([-\w/, ]+):", message)
            message = (message if message.startswith("the following arguments are required: ") else
                       "Check %s with --help" % named[1] if named else "Check local command arguments with --help.")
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
        if cmd == "w1":
            c.add_argument("--base", metavar="BRANCH",
                           help="Merged branch, for example main. Its files outside the packages become the new baseline")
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
            mode = c.add_mutually_exclusive_group()
            mode.add_argument("--snapshot", action="store_true")
            mode.add_argument("--focused", action="store_true",
                              help="Refuse broad or redundant diagnostics during editing")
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


def reads(a):
    """Questions that change no task, evidence or assignment, so a long check need not block them."""
    return (a.command in ("status", "timings")
            or (a.command, getattr(a, "action", None)) in (
                ("admit", "status"), ("relay", "show"), ("target", "plan")))


def locked(root, a):
    """Run one command while no other command changes this project or its shared task."""
    import relay
    from contextlib import nullcontext
    with lease(root) if reads(a) else lease(root, 2):  # Another short command may end in a moment.
        shared_plan = a.command == "relay" and a.action == "open"
        if a.command == "w1":
            import flow
            shared_plan = "relay" in read(root, flow.TASK)
        if shared_plan:
            from coordination import planning_guard
            coordination_guard = planning_guard(root)
        else:
            coordination_guard = nullcontext()
        with coordination_guard, relay.guard(root, a):
            result = execute(a)
            if a.command in ("start", "e1", "i1", "w1", "pause", "resume", "raise-issue",
                             "resolve", "qualify", "review", "seal", "verify", "archive"):
                from performance import observe

                observe(root, a.command, a, result)
    return result


def watch(root, a):
    """Answer from the files as they are now. Every record is replaced in one step, so none is half written."""
    import relay
    try:
        with relay.guard(root, a, watch=True):
            result = execute(a)
    except ValueError as exc:  # A lasting mistake such as a wrong name, or files that the check is changing.
        raise Busy("Project busy. Retry after the active check" + (". For now: " + str(exc) if told(exc) else "")) from None
    except (OSError, KeyError, TypeError, AttributeError):
        raise Busy("Project busy. Retry after the active check") from None
    return dict(result, busy=True, **({"next": "wait for the running command"} if "next" in result else {}))


def reason(err):
    """The first cause of a refused local input, in words that never quote a name or content of it."""
    if isinstance(err, Stated):
        return str(err)
    found = None
    while err is not None:
        # Only the tools replace an error with an own sentence "from None". Python's errors can quote the input.
        found = (str(err) if isinstance(err, Stated) or type(err) is ValueError and err.__suppress_context__
                 else "An input file was not found. Give its path from the project root" if isinstance(err, FileNotFoundError)
                 else "An input file is not valid JSON at line %d, column %d" % (err.lineno, err.colno)
                 if isinstance(err, json.JSONDecodeError)
                 else "An input file is not UTF-8 text" if isinstance(err, UnicodeDecodeError) else found)
        err = err.__context__
    return found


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
            resolved = a.root.resolve(strict=True)
            try:
                result = locked(resolved, a)
            except Busy:
                if not reads(a):
                    raise
                result = watch(resolved, a)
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
            if a.command in (*ATTENTION, "motion", "retention") and result.get("attention"):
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
        known = told(err) or isinstance(err, (worker.Pending, lanes.Denied))
        text = str(err) if known else "Check root, files, schema and evidence"
        if a.command in LOCAL and a.command != "system" and not isinstance(err, (Stated, Named, Busy)):
            text = reason(err) or "Check local files, format, size and required parameters."
        if a.command == "route" and not known:
            text = (
                "Stop. Check the root, binding via plan, version and active task. "
                "For shared sessions check relay show and status --brief."
            )
        # A file name can hold control characters for the terminal.
        print("Loomix: " + "".join(c if c.isprintable() or c == "\n" else "?" for c in text), file=sys.stderr)
        return 2


if __name__ == "__main__":
    os.umask(0o077)
    sys.stdout.reconfigure(encoding="utf8")
    sys.stderr.reconfigure(encoding="utf8")
    sys.exit(main())
