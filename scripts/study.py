"""Check traceability in an explicitly provided, de-identified study summary."""

import re

from intake import read_local
from workspace import need, parse

METHODS = {"interview", "usability", "survey", "analytics", "experiment", "diary",
           "observation", "review", "desk", "service", "accessibility"}


def register(sub):
    p = sub.add_parser("study", allow_abbrev=False, help="Audit references in a local UX summary")
    p.add_argument("--input", required=True)


def label(value):
    return isinstance(value, str) and re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]{0,39}", value)


def text(value):
    return isinstance(value, str) and value.strip() and value.isprintable() and len(value) <= 2000


def index(rows, fields):
    need(isinstance(rows, list) and len(rows) <= 2000, "Use a bounded list")
    result = {}
    for row in rows:
        need(type(row) is dict and set(row) == set(fields.split()) and label(row["id"])
             and row["id"] not in result, "Invalid study item")
        result[row["id"]] = row
    return result


def check(data):
    need(type(data) is dict and set(data) == {"decision", "sources", "findings", "limits"}
         and text(data["decision"]) and isinstance(data["limits"], list)
         and all(text(s) for s in data["limits"]), "Invalid study")
    sources = index(data["sources"], "id method scope unit observation")
    findings = index(data["findings"], "id claim type support contrary confidence next owner measure")
    flags = []

    def flag(code, pos=0):
        flags.append(dict(code=code, item=pos))

    if not data["limits"]:
        flag("state-limits")
    if not findings:
        flag("no-findings")
    for source in sources.values():
        need(source["method"] in METHODS and text(source["observation"])
             and text(source["scope"]) and label(source["unit"]), "Check source data")
    for n, f in enumerate(findings.values(), 1):
        need(text(f["claim"]) and f["type"] in {"observation", "interpretation", "hypothesis"}
             and f["confidence"] in {"low", "medium", "high"}
             and all(type(f[k]) is str and (not f[k] or text(f[k]))
                     for k in ("next", "owner", "measure")), "Check finding")
        for key in ("support", "contrary"):
            refs = f[key]
            need(isinstance(refs, list) and all(label(v) for v in refs)
                 and len(set(refs)) == len(refs), "Invalid reference")
            if set(refs) - sources.keys():
                flag("unresolved-source", n)
        need(not set(f["support"]) & set(f["contrary"]), "Classify evidence separately")
        if not f["support"] and f["type"] != "hypothesis":
            flag("unsupported-claim", n)
        if f["type"] == "hypothesis" and f["confidence"] != "low":
            flag("unvalidated-hypothesis", n)
        if f["contrary"]:
            flag("reconcile-counterevidence", n)
        if f["confidence"] == "high":
            units = {sources[k]["unit"] for k in f["support"] if k in sources}
            if len(units) < 2:
                flag("single-origin", n)
            if not any(sources[k]["method"] not in {"review", "desk"} for k in f["support"] if k in sources):
                flag("expert-only", n)
        if not all(f[k] for k in ("next", "owner", "measure")):
            flag("incomplete-follow-up", n)
    return dict(attention=bool(flags), sources=len(sources), findings=len(findings), flags=flags,
                scope="Reference checks only. No validity, representativeness or accessibility verdict.")


def command(root, a):
    return check(parse(read_local(root, a.input, 1024 * 1024).decode("utf-8-sig")))
