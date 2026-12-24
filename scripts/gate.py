"""Adapter protocol and fail-closed local evidence. Local receipts are not signatures."""

import json
import os
import secrets
import subprocess
import sys
import tempfile

from models import generate
from workspace import CACHE, HOME, digest, need, parse, plan, read, safe, save

LIMIT = 16 * 1024**2


def invoke(c, root, packet):
    argv = [a.replace("{loom}", str(HOME)) for a in c["argv"]]
    if argv[0] == "{python}":
        argv[0] = sys.executable
    need(not argv[0].lower().endswith((".cmd", ".bat")), "Use a reviewed executable adapter")
    try:
        wire = json.dumps(packet, ensure_ascii=True).encode("ascii")
        with tempfile.TemporaryDirectory(prefix="loom-cache-") as cache:
            if c["argv"][0] == "{python}":
                argv[1:1] = ["-X", "utf8", "-X", "pycache_prefix=" + cache]
            result = subprocess.run(
                argv,
                input=wire,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                cwd=root,
                timeout=300,
                env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONPYCACHEPREFIX=cache),
            )
        need(result.returncode == 0 and len(result.stdout) <= LIMIT, "Process failed")
        return parse(result.stdout.decode("utf8"))
    except (OSError, subprocess.SubprocessError, ValueError):
        raise ValueError("Check failed or returned invalid JSON: " + c["id"]) from None


def counts(data, name):
    need(
        type(data) is dict
        and set(data) == {"passed", "failed", "skipped"}
        and all(type(n) is int for n in data.values())
        and data["passed"] > 0
        and data["failed"] == data["skipped"] == 0,
        "Incomplete or skipped: " + name,
    )


def metrics(m):
    return dict(
        states=m["states"],
        edges=m["edges"],
        pairs=m["pairs"],
        routes=len(m["routes"]),
        steps=sum(map(len, m["routes"])),
    )


def validate(record, p, cfg):
    need(
        type(record) is dict
        and set(record) == {"candidate", "checks", "models", "run"}
        and record["candidate"] == p["candidate"]
        and type(record["run"]) is str
        and len(record["run"]) == 32,
        "Wrong candidate",
    )
    need(
        type(record["checks"]) is dict and set(record["checks"]) == set(p["checks"]),
        "Check list changed",
    )
    for k, v in record["checks"].items():
        counts(v, k)
    expected = {c["id"]: metrics(generate(c["graph"])) for c in cfg["models"]}
    need(digest(expected) == digest(record["models"]), "Model coverage changed")


def run(root, p, cfg, trust, qualify):
    key = p["candidate"]
    need(trust == key, "Review the checkout and adapters first. Supply --trust with the full candidate")
    if qualify:
        need(not p["missing"], "Complete missing obligations in plan")
    record = dict(candidate=key, run=secrets.token_hex(16), checks={}, models={})
    # Invalidate earlier approvals before the first process, even if this attempt crashes.
    save(root, CACHE + key + ".json", {"status": "incomplete"})
    for c in cfg["checks"]:
        result = invoke(c, root, {"id": c["id"]})
        counts(result, c["id"])
        record["checks"][c["id"]] = result
    for c in cfg["models"]:
        m = generate(c["graph"])
        actual = invoke(c, root, dict(id=c["id"], routes=m["routes"]))
        need(actual == m["expected"], "State trace mismatch: " + c["id"])
        record["models"][c["id"]] = metrics(m)
    need(p["checks"] or p["models"], "No tests configured")
    need(plan(root, p["level"])[0] == p, "Project changed while testing")
    validate(record, p, cfg)
    if qualify:
        from flow import compare

        compare(p, record)
    status = "qualified" if qualify else "tested"
    save(root, CACHE + key + ".json", dict(status=status, record=record))
    return dict(status=status, **record)


def evidence(root, p, cfg, command, candidate=None, reviewer=None, finding=None, role=None):
    key = p["candidate"]
    path = CACHE + key + ".json"
    need(not p["missing"] and safe(root, path).is_file(), "No complete evidence. Run qualify")
    obj = read(root, path)
    need(obj["status"] in ("qualified", "reviewing", "reviewed", "sealed"), "Rerun qualify")
    validate(obj["record"], p, cfg)
    if "task" in p:
        from flow import approvals, compare

        compare(p, obj["record"])
        result = approvals(root, p, obj, command, candidate, reviewer, finding, role)
        if result:
            return result
    elif command == "review":
        need(
            obj["status"] == "qualified"
            and candidate == key
            and reviewer
            and finding
            and reviewer.strip()
            and len(finding.strip()) >= 12,
            "Independent review and counterexample required",
        )
        obj.update(
            status="reviewed",
            review=dict(reviewer=reviewer, finding=finding, record=digest(obj["record"])),
        )
        save(root, path, obj)
        return {"status": "reviewed", "candidate": key}
    if "task" not in p and (p["review"] or "review" in obj):
        r = obj.get("review", {})
        need(
            obj["status"] in ("reviewed", "sealed")
            and r.get("record") == digest(obj["record"])
            and r.get("reviewer", "").strip()
            and len(r.get("finding", "").strip()) >= 12,
            "Independent review pending",
        )
    seal = digest([p, obj["record"], obj.get("reviews", obj.get("review"))])
    if command == "seal" and obj["status"] != "sealed":
        obj.update(status="sealed", seal=seal)
        save(root, path, obj)
    need(obj["status"] == "sealed" and obj["seal"] == seal, "Missing or changed seal")
    if command == "release":
        need(p["level"] == "release" and p["artifacts"], "Use release level with named artifacts")
    return dict(
        status="verified",
        seal=seal,
        **obj["record"],
        artifacts=p["artifacts"],
        review=obj.get("reviews", obj.get("review")),
    )
