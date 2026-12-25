"""Loom Lite project lifecycle. Use an isolated, trusted Python installation."""

import argparse
import json
import os
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import flow
import agents
import benchmark
import relay
import orca
import intake
import presence
import prose
from gate import evidence, run
from profiles import CATALOG, LEVELS, discover
from workspace import (
    CACHE,
    LOCK,
    VERSION,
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
LOCAL = {"intake": intake, "presence": presence, "prose": prose}


def report(root, a):
    from dashboard import render

    data = dict(plan={}, audit={}, evidence={"status": "unverified"})
    try:
        if flow.active(root):
            data["workflow"] = flow.command(
                root, argparse.Namespace(command="status", level=a.level)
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


def sync(root, command, apply):
    config(root)
    before = read(root, LOCK)
    now = view(project_names(inventory(root, False)))
    backup = CACHE + "previous.json"
    if command == "rollback":
        after = read(root, backup)
        need(after["paths"] == now["paths"], "Restore original source paths first")
    else:
        after = now
    diff = dict(command=command, previous=before, proposed=after, changed=before != after)
    if apply and before != after:
        if command == "adapt":
            need(
                before["version"] == now["version"] and before["engine"] == now["engine"],
                "Use upgrade after reviewing the changed installation",
            )
        if command == "upgrade":
            save(root, backup, before)
        save(root, LOCK, after)
        diff["applied"] = True
    return diff


def execute(a):
    root = a.root.resolve(strict=True)
    need(root.is_dir(), "Select project root")
    cmd = a.command
    if cmd in LOCAL:
        return LOCAL[cmd].command(root, a)
    if cmd in ("host", "agents"):
        return agents.command(root, a)
    if cmd == "benchmark":
        return benchmark.command(root, a)
    if cmd == "relay":
        return relay.command(root, a)
    if cmd == "orca":
        return orca.command(root, a)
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
        return init(root, a.profile, a.goal, a.level)
    if cmd in ("adapt", "upgrade", "rollback"):
        return sync(root, cmd, a.apply)
    if cmd in ACTIONS:
        return flow.command(root, a)
    if cmd == "report":
        return report(root, a)
    if cmd == "design":
        from bridges import observe

        return observe(root, a)
    p, cfg = plan(root, "release" if cmd == "release" else a.level)
    if cmd == "handoff":
        return flow.handoff(root, p, cfg)
    if cmd == "checkpoint":
        return flow.checkpoint(root, p, cfg, a.candidate)
    if cmd == "plan":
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
    if cmd in ("test", "qualify"):
        return run(root, p, cfg, a.trust, cmd == "qualify")
    return evidence(
        root,
        p,
        cfg,
        cmd,
        getattr(a, "candidate", None),
        getattr(a, "reviewer", None),
        getattr(a, "finding", None),
        getattr(a, "role", None),
    )


class Parser(argparse.ArgumentParser):
    def error(self, message):
        if any(arg in LOCAL for arg in sys.argv[1:]):
            message = "Перевірте аргументи локальної команди. Довідка доступна через --help."
        super().error(message)


def main():
    parser = Parser(description=__doc__)
    parser.add_argument("--version", action="version", version=VERSION)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--session", help="Current writer / reviewer session in shared mode")
    sub = parser.add_subparsers(dest="command", required=True)
    for module in (agents, benchmark, relay, orca, *LOCAL.values()):
        module.register(sub)
    for cmd in (
        "inspect init plan audit doctor adapt upgrade rollback test qualify review seal verify release report checkpoint handoff design".split()
        + ACTIONS
    ):
        c = sub.add_parser(cmd)
        if cmd == "design":
            c.add_argument("--record", action="store_true")
            c.add_argument("--environment")
            c.add_argument("--observer")
        if cmd == "start":
            c.add_argument("--task", required=True)
            c.add_argument("--mode", choices=flow.MODES, default="FULL")
            for flag in ("recipient", "design", "two-pass"):
                c.add_argument("--" + flag, action="store_true")
        if cmd in ("pause", "resume", "archive", "raise-issue", "resolve"):
            c.add_argument("--reason", required=True)
        if cmd == "archive":
            c.add_argument("--task", required=True)
        if cmd in ("raise-issue", "resolve"):
            c.add_argument("--issue", required=True)
        if cmd == "raise-issue":
            c.add_argument("--severity", choices=["blocker", "major", "minor"], required=True)
            c.add_argument("--requirement", required=True)
        if cmd == "checkpoint":
            c.add_argument("--candidate", required=True)
        if cmd == "review":
            c.add_argument("--role", choices=["product", "technical"], default="product")
        if cmd == "init":
            c.add_argument("--profile", action="append", choices=sorted(CATALOG), default=[])
            c.add_argument("--goal", default="")
        if cmd in ("adapt", "upgrade", "rollback"):
            c.add_argument("--apply", action="store_true")
        elif cmd not in ("inspect", "release"):
            c.add_argument("--level", choices=LEVELS)
        if cmd in ("test", "qualify"):
            c.add_argument("--trust", required=True)
        if cmd == "review":
            for field in ("candidate", "reviewer", "finding"):
                c.add_argument("--" + field, required=True)
    a = parser.parse_args()
    try:
        need(__debug__, "Do not run with optimization")
        if (
            (a.command == "design" and not a.record)
            or a.command in LOCAL
            or a.command
            in ("inspect", "init", "plan", "doctor", "audit", "agents", "host", "benchmark")
            or (a.command == "orca" and a.action == "probe")
            or (a.command in ("adapt", "upgrade", "rollback") and not a.apply)
        ):
            result = execute(a)
        else:
            resolved = a.root.resolve(strict=True)
            with lease(resolved), relay.guard(resolved, a):
                result = execute(a)
        if result is False:
            return 1
        if result is not None:
            print(json.dumps(result, indent=2, ensure_ascii=False))
            if a.command in LOCAL and result["attention"]:
                return 1
            if a.command == "benchmark" and result.get("complete") is False:
                return 1
        return 0
    except (
        ValueError,
        OSError,
        TypeError,
        AttributeError,
        KeyError,
        IndexError,
        RecursionError,
    ) as err:
        text = str(err) if type(err) is ValueError else "Check root, files, schema and evidence"
        if a.command in LOCAL:
            text = "Перевірте локальні файли, формат, розмір та обов’язкові параметри."
        print("Loom: " + text, file=sys.stderr)
        return 2


if __name__ == "__main__":
    os.umask(0o077)
    sys.stdout.reconfigure(encoding="utf8")
    sys.stderr.reconfigure(encoding="utf8")
    sys.exit(main())
