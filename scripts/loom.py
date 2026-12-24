"""Loom Lite project lifecycle. Use an isolated, trusted Python installation."""
import argparse
import html
import json
import os
from pathlib import Path
import shutil
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from profiles import CATALOG, LEVELS, discover
from workspace import (VERSION, CACHE, LOCK, lease, config, init, inventory, need, plan,
                       project_names, read, replace, safe, save, view)
from gate import run, evidence


def report(root, p, cfg, audit):
    try:
        current = evidence(root, p, cfg, "verify")
    except (ValueError, KeyError, TypeError, OSError, AttributeError):
        current = {"status":"unverified"}
    data = {"plan":p, "audit":audit, "evidence":current}
    rows = ""
    for key, obj in data.items():
        rows += ("<details open><summary>"+key+"</summary><pre>"+
                 html.escape(json.dumps(obj, indent=2, ensure_ascii=False))+"</pre></details>")
    page = """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<title>Loom Lite • Evidence</title><style>
body{max-width:58rem;margin:5vw auto;background:#f5f6f3;color:#163334;font:16px system-ui;padding:1rem}
summary{font-size:1.25rem;cursor:pointer;text-transform:capitalize}
pre{white-space:pre-wrap;overflow-wrap:anywhere;font:14px/1.55 monospace}
details{background:white;margin:1rem 0;padding:1rem;border-radius:10px}
</style><h1>Loom Lite · """+current["status"]+"</h1>"+rows+"</html>"
    save(root, CACHE+"report.json", data)
    replace(root, CACHE+"report.html", page.encode())
    return {"status":current["status"],"report":CACHE+"report.html"}


def sync(root, command, apply):
    config(root)
    before = read(root, LOCK)
    now = view(project_names(inventory(root,False)))
    backup = CACHE+"previous.json"
    if command == "rollback":
        after = read(root,backup)
        need(after["paths"] == now["paths"], "Restore original source paths first")
    else:
        after = now
    diff = dict(command=command, previous=before, proposed=after, changed=before!=after)
    if apply and before!=after:
        if command=="adapt":
            need(before["version"]==now["version"] and before["engine"]==now["engine"],
                 "Use upgrade after reviewing the changed installation")
        if command=="upgrade":
            save(root,backup,before)
        save(root,LOCK,after)
        diff["applied"] = True
    return diff


def execute(a):
    root = a.root.resolve(strict=True)
    need(root.is_dir(), "Select project root")
    cmd = a.command
    if cmd == "inspect":
        names = project_names(inventory(root,False))
        return dict(files=len(names),**discover(names))
    if cmd == "init":
        return init(root, a.profile, a.goal, a.level)
    if cmd in ("adapt","upgrade","rollback"):
        return sync(root,cmd,a.apply)
    p,cfg = plan(root, "release" if cmd=="release" else a.level)
    if cmd == "plan":
        return p
    if cmd == "doctor":
        tools = sorted({t for k in p["profiles"] for t in CATALOG[k][2]})
        return dict(version=VERSION, host=sys.platform, python=sys.version.split()[0],
                    found={t:bool(shutil.which(t)) for t in tools}, missing=p["missing"])
    if cmd in ("audit","report"):
        lock = read(root,LOCK)
        audit = dict(discovery=lock["discovery"],tasks={k:CATALOG[k][1] for k in p["profiles"]},
                     missing=p["missing"], scope="Structure and declared checks only")
        if cmd=="report":
            return report(root,p,cfg,audit)
        print(json.dumps(audit, ensure_ascii=False, indent=2))
        return None if not p["missing"] else False
    if cmd in ("test","qualify"):
        return run(root,p,cfg,a.trust,cmd=="qualify")
    return evidence(root,p,cfg,cmd,getattr(a,"candidate",None),getattr(a,"reviewer",None),
                    getattr(a,"finding",None))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version",action="version",version=VERSION)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    sub = parser.add_subparsers(dest="command", required=True)
    for cmd in "inspect init plan audit doctor adapt upgrade rollback test qualify review seal verify release report".split():
        c = sub.add_parser(cmd)
        if cmd == "init":
            c.add_argument("--profile", action="append", choices=sorted(CATALOG),default=[])
            c.add_argument("--goal",default="")
        if cmd in ("adapt","upgrade","rollback"):
            c.add_argument("--apply", action="store_true")
        elif cmd not in ("inspect","release"):
            c.add_argument("--level",choices=LEVELS)
        if cmd in ("test","qualify"):
            c.add_argument("--trust",required=True)
        if cmd == "review":
            for field in ("candidate","reviewer","finding"):
                c.add_argument("--"+field,required=True)
    a = parser.parse_args()
    try:
        need(__debug__, "Do not run with optimization")
        if a.command in ("inspect","init","plan","doctor","audit") or (
                a.command in ("adapt","upgrade","rollback") and not a.apply):
            result = execute(a)
        else:
            with lease(a.root.resolve(strict=True)):
                result = execute(a)
        if result is False:
            return 1
        if result is not None:
            print(json.dumps(result, indent=2, ensure_ascii=False))
        return 0
    except (ValueError, OSError, TypeError, AttributeError, KeyError, IndexError, RecursionError) as err:
        text = str(err) if type(err) is ValueError else "Check root, files, schema and evidence"
        print("Loom: "+text, file=sys.stderr)
        return 2


if __name__ == "__main__":
    os.umask(0o077)
    sys.stdout.reconfigure(encoding="utf8")
    sys.stderr.reconfigure(encoding="utf8")
    sys.exit(main())
