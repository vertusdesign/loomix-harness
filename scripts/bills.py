"""Compare prepaid subscriptions with monthly allowances using integer minor units."""

import re

from intake import read_local
from workspace import need, parse


def register(sub):
    cmd = sub.add_parser("bills", allow_abbrev=False, help="Compare local subscription scenarios")
    cmd.add_argument("--input", required=True, help="Local JSON schedule and monthly use")


def natural(value):
    return type(value) is int and 0 <= value <= 10**9


def records(rows, keys):
    need(type(rows) is list and 1 <= len(rows) <= 24, "Use 1 to 24 entries")
    ids = set()
    for row in rows:
        need(type(row) is dict and row.keys() == keys, "Check entry fields")
        key = row["id"]
        need(type(key) is str and re.fullmatch(r"[a-z][a-z0-9-]{0,31}", key) and key not in ids,
             "Use distinct public identifiers")
        ids.add(key)
    return rows


def compare(spec):
    need(type(spec) is dict and spec.keys() == {"currency", "plans", "scenarios"}
         and type(spec["currency"]) is str and re.fullmatch("[A-Z]{3}", spec["currency"]),
         "Use a single currency code")
    plans = records(spec["plans"], {"id", "term_months", "fee", "included", "extra"})
    scenarios = records(spec["scenarios"], {"id", "usage"})
    for plan in plans:
        need(type(plan["term_months"]) is int and plan["term_months"] in (1, 12)
             and all(natural(plan[key]) for key in ("fee", "included", "extra")),
             "Use whole minor units, monthly or annual terms and a monthly allowance")
    rows = []
    for scenario in scenarios:
        usage = scenario["usage"]
        need(type(usage) is list and 1 <= len(usage) <= 60 and all(map(natural, usage)),
             "Provide 1 to 60 months of observed or estimated whole units")
        for plan in plans:
            term = plan["term_months"]
            terms = (len(usage) + term - 1) // term
            committed = terms * plan["fee"]
            excess = sum(max(0, amount - plan["included"]) for amount in usage)
            charges = excess * plan["extra"]
            # Return large currency values as decimal strings for lossless JSON interchange.
            rows.append(dict(scenario=scenario["id"], plan=plan["id"], months=len(usage),
                             paid_months=terms * term, fee=str(committed), extra_units=excess,
                             overage=str(charges), total=str(committed + charges)))
    return {"currency": spec["currency"], "minor_units": True, "rows": rows}


def command(root, a):
    return compare(parse(read_local(root, a.input, 64 * 1024).decode("utf-8-sig")))
