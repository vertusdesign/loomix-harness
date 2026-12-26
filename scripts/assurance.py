"""Offline checks on declared behavior and access evidence. No application code runs."""

import re

from intake import read_local
from workspace import digest, need, parse

ERROR = "Check the engineering contract, identifiers and evidence"
HEX = re.compile("[a-f0-9]{64}")
KINDS = {"refactor": {"normal", "boundary", "failure", "recovery", "rollback"},
         "security": {"allowed", "denied", "other-owner", "redaction", "revoked"}}


def register(sub):
    parser = sub.add_parser("assurance", help="Compare observable results with frozen expectations",
                            allow_abbrev=False)
    parser.add_argument("--input", required=True)


def document(root, name):
    need(type(name) is str and name.endswith(".json"), ERROR)
    return parse(read_local(root, name, 4 * 2 ** 20).decode("utf-8-sig"))


def fields(obj, keys):
    need(type(obj) is dict and set(obj) == set(keys.split()), ERROR)


def code(value):
    need(type(value) is str and re.fullmatch("[a-z][a-z0-9-]{0,63}", value), ERROR)
    return value


def trace(obj):
    fields(obj, "result state effects")
    need(all(type(obj[k]) is str and HEX.fullmatch(obj[k]) for k in obj), ERROR)


def check(root, name):
    data = document(root, name)
    fields(data, "schema source revision contract observations")
    need(type(data["schema"]) is int and data["schema"] == 1
         and data["source"] in ("measured", "fixture") and HEX.fullmatch(data["revision"]), ERROR)
    spec, rows = data["contract"], data["observations"]
    fields(spec, "scope cases")
    scope = spec["scope"]
    need(type(scope) is list and 0 < len(scope) == len(set(scope))
         and set(scope) <= KINDS.keys(), ERROR)
    cases = spec["cases"]
    need(type(cases) is dict and 1 <= len(cases) <= 500 and type(rows) is dict
         and rows.keys() <= cases.keys(), ERROR)
    missing = set().union(*(KINDS[k] for k in scope))
    flags = []
    for key, case in cases.items():
        code(key)
        kind = case["kind"]
        fields(case, "kind expected writes" if kind in KINDS["security"] else "kind expected")
        need(any(kind in KINDS[k] for k in scope), ERROR)
        missing.discard(kind)
        trace(case["expected"])
        denied = kind in ("denied", "other-owner", "revoked")
        if kind in KINDS["security"]:
            need(type(case["writes"]) is int and 0 <= case["writes"] <= 10**9
                 and (not denied or case["writes"] == 0), ERROR)
        if key not in rows:
            flags.append([key, "missing"])
            continue
        row = rows[key]
        if kind in KINDS["refactor"]:
            fields(row, "before after")
            trace(row["before"])
            if row["before"] != case["expected"]:
                flags.append([key, "baseline-mismatch"])
        else:
            fields(row, "after decision writes disclosures")
            need(row["decision"] in ("allow", "deny") and all(
                type(row[k]) is int and 0 <= row[k] <= 10**9 for k in ("writes", "disclosures")), ERROR)
            if row["decision"] != ("deny" if denied else "allow"):
                flags.append([key, "access"])
            if row["writes"] != case["writes"]:
                flags.append([key, "unexpected-write"])
            if row["disclosures"]:
                flags.append([key, "disclosure"])
        trace(row["after"])
        for part, expected in case["expected"].items():
            if row["after"][part] != expected:
                flags.append([key, part])
    return dict(source=data["source"], revision=data["revision"], admission=False, cases=len(cases),
                contract=digest(spec), flags=flags, missing=sorted(missing), attention=bool(flags or missing))


def command(root, a):
    return check(root, a.input)


def validate_policy(policy):
    # Fixed, non-overlapping filenames. A report may never exclude source code from the revision.
    need(type(policy) is dict and policy and set(policy) <= {
        "architecture", "assurance", "capacity", "contract"
    } and all(name == ".loom/" + key + ".json" for key, name in policy.items())
         and ("contract" in policy) == bool({"capacity", "assurance"} & policy.keys()), ERROR)


def gates(root, files, policy, result):
    """Add obligations without replacing native checks or trusting self-reported passes."""
    validate_policy(policy)
    reports = {policy[k] for k in ("capacity", "assurance") if k in policy}
    revision = digest({k: v for k, v in files.items() if k not in reports})
    statuses = {}
    rules = {}
    if reports and policy["contract"] in files:
        rules = document(root, policy["contract"])
        need(type(rules) is dict and rules.keys() == policy.keys() - {"contract", "architecture"}, ERROR)
    for key, path in sorted(policy.items()):
        if key == "contract":
            continue
        why = "missing"
        if path in files:
            if key == "architecture":
                import architecture
                why = "findings" if architecture.check(root, path)["attention"] else "passed"
            elif key in rules:
                if key == "capacity":
                    import capacity
                    report = capacity.check(root, path)
                else:
                    report = check(root, path)
                if report["contract"] != digest(rules[key]):
                    why = "contract-changed"
                elif report["source"] != "measured":
                    why = "fixture"
                elif report.get("revision") != revision:
                    why = "stale"
                else:
                    why = "findings" if report["attention"] else "passed"
        statuses[key] = why
        if why != "passed":
            result["missing"].append("engineering/" + key + "/" + why)
    result["engineering"] = dict(revision=revision, checks=statuses)
