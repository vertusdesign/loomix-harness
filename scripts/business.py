"""Evaluate explicit business scenarios offline. No imputation or spending authority."""

from datetime import date
from fractions import Fraction as F
from math import ceil
import re

from intake import read_local
from workspace import need, parse


def register(sub):
    p = sub.add_parser("business", allow_abbrev=False, help="Review aggregate business scenarios",
                       description="Review local aggregates. Exit 0 for no findings, 1 for decision risks, "
                                   "2 for invalid input. No result authorizes action.")
    p.add_argument("--input", required=True, help="Local JSON, see references/business-models.md")


def fields(row, names):
    need(type(row) is dict and row.keys() == set(names.split()), "Check fields")


def label(value):
    need(type(value) is str and re.fullmatch("[a-z][a-z0-9-]{0,39}", value), "Use public IDs")
    return value


def integer(n, low=0, high=10**12):
    need(type(n) is int and low <= n <= high, "Out of range")
    return n


def values(row, names):
    fields(row, names)
    return [integer(row[k]) for k in names.split()]


def rows(items, maximum=24):
    need(type(items) is list and 1 <= len(items) <= maximum, "Check list size")
    return items


def ratio(a, b):
    return F(a, b) if b else None


def render(x):
    """Serialize exact counts and money as strings. Round only for display."""
    if isinstance(x, dict):
        return {k: render(v) for k, v in x.items()}
    if type(x) is int:
        return str(x)
    if isinstance(x, F):
        scaled = round(x * 10**8)
        whole, tail = divmod(abs(scaled), 10**8)
        return ("-" if scaled < 0 else "") + f"{whole}.{tail:08d}".rstrip("0").rstrip(".")
    return x


def flag(issues, condition, reason):
    if condition:
        issues.append(reason)


def operating(d, issues):
    units, price, cogs, variable, fixed, current, due = values(
        d, "units price unit_cogs unit_other_variable fixed current_assets current_liabilities")
    sales = price * units
    margin = price - cogs - variable
    profit = units * margin - fixed
    flag(issues, not sales, "no-sales-base")
    flag(issues, margin <= 0, "no-positive-unit-contribution")
    flag(issues, profit < 0, "operating-loss")
    flag(issues, current < due, "negative-working-capital")
    return dict(revenue=sales, gross_margin=ratio((price - cogs) * units, sales),
                contribution=units * margin, unit_contribution=margin,
                contribution_rate=ratio(units * margin, sales), operating_profit=profit,
                break_even_units=ceil(F(fixed, margin)) if margin > 0 else None,
                working_capital=current - due, current_ratio=ratio(current, due))


def present(flows, rate):
    total = F(0)
    for flow in reversed(flows):
        total = flow + total / (1 + rate)
    return total


def irr(flows):
    # Conventional series only. Never select one of several possible roots.
    if flows[0] >= 0 or min(flows[1:]) < 0 or max(flows[1:]) == 0:
        return None
    lo, hi = F(-99, 100), F(10)
    if present(flows, lo) < 0 or present(flows, hi) > 0:
        return None
    for _ in range(46):
        mid = (lo + hi) / 2
        if present(flows, mid) > 0:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def cash(d, issues):
    fields(d, "opening reserve monthly_bps flows")
    opening = balance = integer(d["opening"])
    floor = integer(d["reserve"])
    rate = F(integer(d["monthly_bps"], 0, 10000), 10000)
    flows = [integer(x, -10**12) for x in rows(d["flows"], 61)]
    need(len(flows) >= 2, "Include month zero and a future month")
    low = opening
    breach = "opening" if opening < floor else None
    recovered = discounted = None
    cumulative = F(0)
    reversed_cash = reversed_pv = False
    for i, x in enumerate(flows):
        balance += x
        cumulative += F(x) / (1 + rate)**i
        low = min(low, balance)
        if balance < floor and breach is None:
            breach = i
        if flows[0] < 0 and balance >= opening and recovered is None:
            recovered = i
        if flows[0] < 0 and cumulative >= 0 and discounted is None:
            discounted = i
        if recovered is not None and balance < opening:
            reversed_cash, recovered = True, None
        if discounted is not None and cumulative < 0:
            reversed_pv, discounted = True, None
    burn = -F(sum(flows[1:]), len(flows) - 1)
    value = present(flows, rate)
    flag(issues, low < floor, "cash-below-reserve")
    flag(issues, value < 0, "negative-npv")
    flag(issues, reversed_cash, "payback-reversed")
    flag(issues, reversed_pv, "discounted-payback-reversed")
    return dict(low_cash=low, closing_cash=balance, funding_gap=max(0, floor - low),
                first_breach_month=breach, monthly_irr=irr(flows), npv=value,
                payback_month=recovered, discounted_payback_month=discounted,
                runway_months=max(0, opening + flows[0] - floor) / burn if burn > 0 else None)


def campaign(d, issues):
    fields(d, "ads marketing attributed incremental contribution_bps")
    ad, spend, credited = (integer(d[k]) for k in ("ads", "marketing", "attributed"))
    need(ad <= spend, "Ad spend must be included")
    margin = F(integer(d["contribution_bps"], -10000, 10000), 10000)
    lift = d["incremental"]
    extra = None if lift is None else integer(lift, -10**12) * margin
    result = None if extra is None else extra - spend
    flag(issues, not ad and credited > 0, "no-ad-cost-base")
    flag(issues, not spend, "no-marketing-cost-base")
    flag(issues, extra is None, "incrementality-unknown")
    flag(issues, result is not None and result < 0, "incremental-loss")
    flag(issues, margin <= 0, "nonpositive-campaign-margin")
    return dict(roas=ratio(credited, ad), incremental_contribution=extra, net_increment=result,
                romi=ratio(result, spend) if result is not None else None,
                break_even_incremental_sales=ceil(spend / margin) if margin > 0 else None)


def acquisition(d, issues):
    fields(d, "acquisition_cost new_customers monthly_bps observed forecast")
    cost = integer(d["acquisition_cost"])
    n = integer(d["new_customers"])
    r = F(integer(d["monthly_bps"], 0, 10000), 10000)
    known, future = d["observed"], d["forecast"]
    need(type(known) is list and type(future) is list and len(known) + len(future) <= 60, "Horizon")
    flows = [integer(x, -10**12) for x in known + future]
    need(n or not flows, "No cohort")
    total, realized, payback = F(0), F(0), None
    for month, x in enumerate(flows, 1):
        total += F(x) / (1 + r)**month
        if month <= len(known):
            realized = total
        if total >= cost and payback is None:
            payback = month
        if payback is not None and total < cost:
            if "cac-payback-reversed" not in issues:
                issues.append("cac-payback-reversed")
            payback = None
    flag(issues, not n, "no-new-customers")
    flag(issues, not future, "no-ltv-forecast")
    flag(issues, payback is not None and payback > len(known), "payback-depends-on-forecast")
    flag(issues, bool(flows) and total < cost, "acquisition-not-covered-at-horizon")
    return dict(cac=ratio(cost, n), observed_pv_per_customer=ratio(realized, n) if known else None,
                projected_ltv=ratio(total, n) if future else None, months=len(flows),
                discounted_cac_payback_month=payback, payback_uses_forecast=bool(payback and payback > len(known)))


def recurring(d, issues):
    base, lost, expand, shrink, new, clients, gone, joined = values(
        d, "opening_mrr lost expansion contraction new_mrr opening_customers churned added")
    need(lost + shrink <= base and gone <= clients, "Cohort losses")
    retained = base - lost - shrink + expand
    end = retained + new
    count = clients - gone + joined
    need(bool(base) == bool(clients) and bool(new) == bool(joined) and bool(gone) == bool(lost)
         and bool(base - lost - shrink) == bool(clients - gone) and (clients > gone or not (shrink or expand)),
         "Paid customers only")
    flag(issues, not base, "empty-start-cohort")
    return dict(mrr=end, arr=end * 12, nrr=ratio(retained, base), grr=ratio(base - lost - shrink, base),
                customer_churn=ratio(gone, clients), arpu=ratio(end, count))


def market(d, issues):
    fields(d, "segments disjoint capacity top_down")
    need(type(d["disjoint"]) is bool, "Verify intersections")
    capacity = integer(d["capacity"])
    top = d["top_down"]
    if top is not None:
        integer(top)
    buckets = {}
    for item in rows(d["segments"]):
        fields(item, "id buyers eligible reachable win_bps annual_price")
        key = label(item["id"])
        need(key not in buckets, "Duplicate segment")
        buyers = integer(item["buyers"])
        eligible = integer(item["eligible"], 0, buyers)
        reach = integer(item["reachable"], 0, eligible)
        wins = F(reach * integer(item["win_bps"], 0, 10000), 10000)
        price = integer(item["annual_price"])
        buckets[key] = dict(tam=buyers * price, sam=eligible * price, expected_wins=wins,
                            unconstrained_sales=wins * price)
    if not d["disjoint"]:
        issues.append("segment-overlap-unresolved")
        return dict(segments=buckets, tam=None, sam=None, som=None)

    def summed(field):
        return sum(row[field] for row in buckets.values())

    wins = summed("expected_wins")
    share = min(F(1), F(capacity) / wins) if wins else F(0)
    flag(issues, wins > capacity, "sales-capacity-binds")
    for bucket in buckets.values():
        bucket["allocated_wins"] = bucket["expected_wins"] * share
    return dict(segments=buckets, tam=summed("tam"), sam=summed("sam"),
                allocation="proportional-to-expected-wins", demand_fraction_served=share if wins else None,
                som=summed("unconstrained_sales") * share, possible_customers=min(capacity, wins),
                top_down_gap=summed("tam") - top if top is not None else None)


def alternatives(d, issues):
    fields(d, "options")
    costs = {}
    for x in rows(d["options"]):
        fields(x, "id annual_cost switching verified_fit")
        key = label(x["id"])
        need(key not in costs, "Duplicate option")
        fee, fit = x["annual_cost"], x["verified_fit"]
        need(fit is None or type(fit) is bool, "Check fit")
        switching = integer(x["switching"])
        flag(issues, fit is False, key + "-failed-fit")
        flag(issues, fee is None, key + "-unknown-price")
        flag(issues, fit is None, key + "-unverified-fit")
        costs[key] = dict(year_one=None if fee is None else integer(fee) + switching, verified_fit=fit)
    need(len(costs) >= 2, "Compare at least two options")
    return costs


def pricing(d, issues):
    old, new, before, after, cost = values(d, "old_price new_price old_units new_units unit_variable")
    change = ratio(2 * (new - old), new + old)
    demand = ratio(2 * (after - before), after + before)
    elasticity = demand / change if change and demand is not None else None
    delta = (new - cost) * after - (old - cost) * before
    flag(issues, elasticity is None, "elasticity-undefined")
    flag(issues, delta < 0, "lower-contribution")
    flag(issues, new <= cost, "no-positive-unit-contribution")
    return dict(arc_elasticity=elasticity, contribution_change=delta,
                match_units=max(0, ceil(F((old - cost) * before, new - cost))) if new > cost else None)


def diagnostics(d, issues):
    fields(d, "segments")
    parts = {}
    n0 = n1 = x0 = x1 = 0
    for row in rows(d["segments"]):
        fields(row, "id before converted_before after converted_after")
        key = label(row["id"])
        a, b, c, e = [integer(row[k]) for k in ("before", "converted_before", "after", "converted_after")]
        need(key not in parts and b <= a and e <= c, "Check segment counts")
        parts[key] = (a, ratio(b, a), c, ratio(e, c))
        n0, x0, n1, x1 = n0 + a, x0 + b, n1 + c, x1 + e
    baseline, current = ratio(x0, n0), ratio(x1, n1)
    within = mix = None
    delta = current - baseline if n0 and n1 else None
    if all(a and c for a, _, c, _ in parts.values()):
        within = sum(F(a, n0) * (q - p) for a, p, c, q in parts.values())
        mix = delta - within
        flag(issues, within * delta < 0, "mix-reverses-direction")
    else:
        issues.append("missing-comparison-base")
    return dict(before=baseline, after=current, difference=delta, within=within, mix=mix)


def experiment(d, issues):
    fields(d, "control treated control_wins treated_wins randomized complete harm min_lift_bps")
    c, t = [integer(d[k], 1) for k in ("control", "treated")]
    baseline = F(integer(d["control_wins"], 0, c), c)
    tested = F(integer(d["treated_wins"], 0, t), t)
    target = F(integer(d["min_lift_bps"], 0, 10000), 10000)
    need(all(type(d[k]) is bool for k in ("randomized", "complete", "harm")), "Check design")
    delta = tested - baseline
    flag(issues, d["harm"], "stop-for-harm")
    flag(issues, not d["randomized"], "observational-only")
    flag(issues, not d["complete"], "window-open")
    flag(issues, delta < target, "below-practical-threshold")
    return dict(control_rate=baseline, treatment_rate=tested, difference=delta,
                relative_lift=ratio(delta, baseline), threshold_gap=delta - target,
                inference="review-design-power-and-uncertainty")


MODELS = dict(operating=operating, cash=cash, campaign=campaign, acquisition=acquisition,
              recurring=recurring, market=market, alternatives=alternatives, pricing=pricing,
              diagnostics=diagnostics, experiment=experiment)


def evaluate(spec):
    fields(spec, "currency period sources scenarios")
    currency = spec["currency"]
    need(type(currency) is str and re.fullmatch("[A-Z]{3}", currency), "One currency")
    label(spec["period"])
    sources = spec["sources"]
    need(type(sources) is dict and 1 <= len(sources) <= 48, "Supply sources")
    for key, source in sources.items():
        label(key)
        fields(source, "as_of basis")
        need(date.fromisoformat(source["as_of"]).isoformat() == source["as_of"], "Use ISO dates")
        need(source["basis"] in ("observed", "estimate", "assumption", "synthetic"), "Specify basis")
    result, attention = {}, []
    for case in rows(spec["scenarios"], 12):
        fields(case, "id models")
        name, models = label(case["id"]), case["models"]
        need(name not in result and type(models) is dict and models and models.keys() <= MODELS.keys(),
             "Choose distinct scenarios and known models")
        computed, issues = {}, []
        for key, model in models.items():
            fields(model, "source inputs")
            src = label(model["source"])
            need(src in sources, "Unresolved evidence")
            computed[key] = dict(source=src, metrics=render(MODELS[key](model["inputs"], issues)))
        action = ("stop" if "stop-for-harm" in issues else
                  "revise" if {"cash-below-reserve", "incremental-loss", "negative-npv",
                               "operating-loss", "no-positive-unit-contribution"} & set(issues) else
                  "investigate" if issues else "review")
        result[name] = dict(models=computed, triage=action, findings=issues)
        if issues:
            attention.append(name)
    return dict(currency=currency, money="minor-units", period=spec["period"], sources=sources,
                scenarios=result, attention=attention, authorizes_action=False)


def command(root, a):
    return evaluate(parse(read_local(root, a.input, 128 * 1024).decode("utf-8-sig")))
