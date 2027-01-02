"""Reconcile de-identified, single-credit paid media exports offline."""

import csv
from datetime import date
import io
import re

from business import fields, integer, label, ratio, render, rows
from intake import read_local
from workspace import need, parse


PLATFORMS = {
    "google": ("extended", "Separate brand searches, remove overlapping YouTube costs and check primary purchase actions."),
    "meta": ("extended", "Match browser and server purchase events and separate view credit from click credit."),
    "tiktok": ("structured", "Separate view-through orders and check the event used for optimization."),
    "linkedin": ("structured", "Trace leads through qualified accounts to closed orders."),
    "microsoft": ("structured", "Separate partner traffic and reconcile imported conversions."),
    "youtube": ("structured", "Isolate video costs from Google totals and separate engaged views."),
    "reddit": ("structured", "Split community placements and verify post-click order quality."),
    "pinterest": ("structured", "Distinguish saves from purchases and check delayed orders."),
    "snapchat": ("structured", "Trace swipe traffic through landing sessions to purchases."),
    "apple": ("structured", "Separate redownloads and verify first paid transactions."),
    "amazon": ("structured", "Separate advertised items from other products on the same order."),
    "x": ("limited", "Review click definitions and verify off-site purchases manually."),
}
COLUMNS = ("type source platform basis as_of start end zone currency event model click_days view_days "
           "complete disjoint_spend spend independent count order revenue").split()
SCOPE = "basis as_of start end zone currency event"
ATTRIBUTION = "model click_days view_days"
COMMON = f"type source {SCOPE} complete count revenue"


def register(sub):
    p = sub.add_parser("ads", allow_abbrev=False, help="Reconcile local ad spend and order claims",
                       description="Exit 0 for no findings, 1 for review, 2 for invalid data. No action authorized.")
    p.add_argument("--input", required=True, help="De-identified local JSON or CSV, see references/ads.md")


def csv_rows(text):
    reader = csv.reader(io.StringIO(text, newline=""), strict=True)
    records = []
    try:
        need(next(reader, []) == COLUMNS, "Check the CSV header")
        for cells in reader:
            if not cells:
                continue
            need(len(cells) == len(COLUMNS) and len(records) < 10000, "Check row width or count")
            record = {}
            for key, value in zip(COLUMNS, cells):
                if value == "":
                    continue
                if key in ("count", "spend", "revenue", "click_days", "view_days"):
                    need(re.fullmatch("[0-9]{1,13}", value), "Use unsigned integers")
                    value = int(value)
                elif key in ("complete", "disjoint_spend", "independent"):
                    need(value in ("true", "false"), "Use true or false")
                    value = value == "true"
                record[key] = value
            if record.get("type") == "report":
                record.setdefault("spend", None)
            records.append(record)
    except csv.Error:
        raise ValueError("Check CSV quoting and field lengths") from None
    return records


def day(value):
    need(type(value) is str and re.fullmatch("[0-9]{4}-[0-9]{2}-[0-9]{2}", value), "Use ISO dates")
    return date.fromisoformat(value)


def validate(record):
    report = record["type"] == "report"
    fields(record, COMMON + (f" platform {ATTRIBUTION} disjoint_spend spend" if report else " independent"))
    need(record["basis"] in ("observed", "synthetic"), "Check evidence basis")
    need(day(record["start"]) <= day(record["end"]) <= day(record["as_of"]), "Check date range")
    zone, currency = record["zone"], record["currency"]
    need(type(zone) is str and re.fullmatch(r"UTC(?:[+-](?:(?:0[0-9]|1[0-3]):[0-5][0-9]|14:00))?", zone),
         "Use a fixed UTC offset")
    need(type(currency) is str and re.fullmatch("[A-Z]{3}", currency), "Check currency")
    need(record["event"] in ("purchase", "lead", "signup", "install"), "Check the event")
    need(type(record["complete"]) is bool, "Declare completeness")
    integer(record["count"])
    integer(record["revenue"])
    if report:
        need(label(record["platform"]) in PLATFORMS, "Choose a supported platform")
        need(type(record["disjoint_spend"]) is bool, "Declare cost overlap")
        if record["spend"] is not None:
            integer(record["spend"])
        need(record["model"] in ("first-click", "last-click", "last-touch"), "Use single credit")
        integer(record["click_days"], 0, 365)
        integer(record["view_days"], 0, 365)
    else:
        need(type(record["independent"]) is bool, "Declare ledger independence")


def evaluate(records):
    sources, reports, details, ledger = {}, {}, {}, None
    issues = set()

    def flag(test, message):
        if test:
            issues.add(message)

    for row in rows(records, 10000):
        need(type(row) is dict and row.get("type") in ("report", "ledger", "order"), "Check record type")
        key = label(row.get("source"))
        if row["type"] == "order":
            fields(row, "type source order revenue")
            orders = details.setdefault(key, {})
            token = label(row["order"])
            flag(token in orders, "duplicate-within-source")
            orders.setdefault(token, set()).add(integer(row["revenue"]))
            continue
        validate(row)
        need(key not in sources, "Use distinct source IDs")
        sources[key] = row
        if row["type"] == "ledger":
            need(ledger is None, "Use one independent ledger")
            ledger = row
        else:
            need(row["platform"] not in reports, "Use one report per platform")
            reports[row["platform"]] = row
    need(reports and details.keys() <= sources.keys(), "Supply reports and resolve order sources")

    for key, source in sources.items():
        orders = details.setdefault(key, {})
        name = source.get("platform", "ledger")
        flag(not source["complete"], name + "-incomplete")
        flag(source["count"] != len(orders) or any(len(v) != 1 for v in orders.values()) or
             source["revenue"] != sum(sum(v) for v in orders.values()), name + "-control-mismatch")
        flag(source["event"] != "purchase", "non-purchase-event")
    for group, keys in ((sources, SCOPE), (reports, ATTRIBUTION)):
        for field in keys.split():
            flag(len({r[field] for r in group.values()}) != 1, "different-" + field)

    claims, platforms, shared = {}, {}, set()
    for name, r in reports.items():
        scope, review = PLATFORMS[name]
        flag(not r["spend"], name + "-missing-or-zero-spend")
        flag(not r["disjoint_spend"], name + "-possible-cost-overlap")
        flag(r["view_days"] and r["model"] != "last-touch", name + "-inconsistent-view-credit")
        flag((day(r["as_of"]) - day(r["end"])).days < max(r["click_days"], r["view_days"]),
             name + "-window-open")
        for token, amounts in details[r["source"]].items():
            if token in claims:
                shared.add(token)
                flag(amounts != claims[token], "conflicting-platform-amounts")
            claims.setdefault(token, set()).update(amounts)
        platforms[name] = dict(support=scope, review=review, spend=render(r["spend"]),
                               claimed_revenue=render(r["revenue"]), orders=r["count"],
                               **{key: r[key] for key in (SCOPE + " " + ATTRIBUTION).split()})

    combined = None
    flag(ledger is None, "missing-ledger")
    if ledger is not None:
        flag(not ledger["independent"], "dependent-ledger")
        sales = details[ledger["source"]]
        flag(claims.keys() - sales.keys(), "unmatched-claims")
        flag(sales.keys() - claims.keys(), "unmatched-sales")
        flag(any(claims[k] != sales[k] for k in claims.keys() & sales.keys()), "ledger-amount-mismatch")
        if not issues:
            spend = sum(r["spend"] for r in reports.values())
            revenue = ledger["revenue"]
            combined = render(dict(currency=ledger["currency"], spend=spend, revenue=revenue,
                                   orders=len(sales), roas=ratio(revenue, spend)))
    # An overlap is reportable even after the independent ledger resolves it.
    flag(shared, "cross-platform-credit")
    confidence = "unresolved" if combined is None else "reconciled-" + ledger["basis"]
    return dict(platforms=platforms, money="minor-units", shared_orders=len(shared), combined=combined,
                confidence=confidence, attention=sorted(issues), authorizes_action=False,
                caveats=["Source independence and completeness require human verification.",
                         "Attributed orders do not establish incremental sales, profit or channel allocation."])


def command(root, a):
    text = read_local(root, a.input, 1024**2).decode("utf-8-sig")
    need(a.input.lower().endswith((".json", ".csv")), "Use JSON or CSV")
    return evaluate(csv_rows(text) if a.input.lower().endswith(".csv") else parse(text))
