"""Check matched product measurements and one hosting plan without running workloads."""

import re

from intake import read_local
from workspace import digest, need, parse

SCHEMA = "loomix-capacity-v1"
ARMS = ("baseline", "candidate")
MATCH = ("id", "workload", "environment", "checks")
PEAK = ("cpu_mcores", "memory_mib", "connections", "iops", "network_kib_s")
LATENCY = ("p50_ms", "p95_ms", "p99_ms")
INVALID = "Check the capacity report format and matched conditions"


def register(sub):
    p = sub.add_parser("capacity", allow_abbrev=False,
                       help="Check behavior, latency, sustained throughput, hosting limits and cost")
    p.add_argument("--input", required=True, help="Project-relative JSON with matched product runs")


def _shape(row, keys, optional=()):
    need(type(row) is dict and set(keys) <= row.keys() <= set(keys).union(optional), INVALID)


def _number(value, low=0, high=10**13):
    need(type(value) is int and low <= value <= high, INVALID)
    return value


def _numbers(row, keys):
    _shape(row, keys)
    for value in row.values():
        _number(value)


def _index(rows):
    need(type(rows) is list and 1 <= len(rows) <= 128, INVALID)
    result = {}
    for row in rows:
        need(type(row) is dict and row.keys() >= set(MATCH), INVALID)
        for key in MATCH:
            _number(row[key], 1, 999999)
        need(row["id"] not in result, INVALID)
        result[row["id"]] = row
    return result


def _latencies(pairs):
    """Nearest ranks from exact millisecond counts. Never expand the histogram."""
    need(type(pairs) is list and len(pairs) <= 32768, INVALID)
    count = last = 0
    for pair in pairs:
        need(type(pair) is list and len(pair) == 2, INVALID)
        last = _number(pair[0], last + 1)
        count += _number(pair[1], 1)
    _number(count)
    ranks = dict.fromkeys(LATENCY)
    seen = 0
    for ms, n in pairs:
        seen += n
        for name, percent in zip(LATENCY, (50, 95, 99)):
            if ranks[name] is None and seen * 100 >= percent * count:
                ranks[name] = ms
    return dict(samples=count, above_p99_rank=count // 100, **ranks)


def _measure(case, run, limits):
    counters = ("errors", "dropped", "unfinished", "queue_start", "queue_end")
    _shape(run, (*MATCH, *counters, "observed", "checks_passed", "elapsed_ms", "latency_ms", "peak"))
    need(all(case[k] == run[k] for k in MATCH), INVALID)
    for key in counters:
        _number(run[key])
    _numbers(run["peak"], PEAK)
    need(run["peak"]["cpu_mcores"] and run["peak"]["memory_mib"], INVALID)
    if run["observed"] is not None:
        _number(run["observed"], 1, 999999)
    need(run["checks_passed"] is None or type(run["checks_passed"]) is bool, INVALID)
    elapsed = _number(run["elapsed_ms"], 1)
    metrics = _latencies(run["latency_ms"])
    n = metrics["samples"]
    enough = n >= max(1000, limits["min_samples"]) and elapsed >= limits["min_window_ms"]
    metrics.update(elapsed_ms=elapsed, throughput_milli_rps=n * 1000000 // elapsed,
                   sample_support="thresholds-met" if enough else "insufficient",
                   peak=run["peak"], **{k: run[k] for k in counters})
    flags = []
    if n and run["latency_ms"][-1][0] > elapsed:
        flags.append("invalid-duration")
    if run["checks_passed"] is not True or run["observed"] != case["expected"]:
        flags.append("behavior")
    if n + run["errors"] + run["dropped"] + run["unfinished"] != case["offered"]:
        flags.append("request-count")
    if run["dropped"] or run["unfinished"]:
        flags.append("lost-work")
    if run["queue_end"] > run["queue_start"]:
        flags.append("backlog")
    if not enough:
        flags.append("sample-support")
    return metrics, flags


def _candidate(case, before, after, limits, usable):
    flags = []
    slack = limits["regression_percent"]
    if after["errors"] * 1000000 > case["max_error_ppm"] * case["offered"]:
        flags.append("error-rate")
    if after["errors"] > before["errors"]:
        flags.append("more-errors")
    if after["samples"] * 1000 < case["min_rps"] * after["elapsed_ms"]:
        flags.append("throughput")
    # Compare fractions before rounding either displayed rate.
    if (after["samples"] * before["elapsed_ms"] * 100
            < before["samples"] * after["elapsed_ms"] * (100 - slack)):
        flags.append("throughput-regression")
    for metric in LATENCY:
        if after[metric] is None:
            continue
        if metric != "p50_ms" and after[metric] > case[metric]:
            flags.append("limit-" + metric)
        if before[metric] is not None and after[metric] * 100 > before[metric] * (100 + slack):
            flags.append("regression-" + metric)
    for key in PEAK:
        if after["peak"][key] > usable[key]:
            flags.append("capacity-" + key)
    return flags


def _project(usage, limits, prices):
    _numbers(usage, ("existing_mib", "durable_mib_day", "expiring_mib_day", "scratch_mib",
                     "monthly_egress_mib", "monthly_operations"))
    days = limits["horizon_days"]
    retained = (usage["existing_mib"] + days * usage["durable_mib_day"]
                + min(days, limits["retention_days"]) * usage["expiring_mib_day"])
    peak = retained + usage["scratch_mib"]

    def bill(units, rate, scale=1024):
        return (units * prices[rate] + scale - 1) // scale

    charges = dict(
        fixed=prices["fixed_micros"],
        storage=bill(peak, "storage_micros_gib"),
        backup=bill(retained * prices["backup_copies"], "backup_micros_gib"),
        egress=bill(usage["monthly_egress_mib"], "egress_micros_gib"),
        operations=bill(usage["monthly_operations"], "operations_micros_million", 1000000),
    )
    return dict(retained_mib=retained, peak_mib=peak, charges_micros=charges,
                monthly_micros=sum(charges.values()))


def contract(data):
    """Extract the independently frozen inputs. Observations never set the targets."""
    keys = ("schema", "limits", "prices", "cases")
    _shape(data, keys, ("source", "revision", *ARMS))
    need(data["schema"] == SCHEMA, INVALID)
    limits, prices = data["limits"], data["prices"]
    _numbers(limits, (*PEAK, "disk_mib", "monthly_micros", "horizon_days", "retention_days",
                      "min_samples", "min_window_ms", "reserve_percent", "regression_percent"))
    for key in ("horizon_days", "retention_days", "min_samples", "min_window_ms",
                "disk_mib", "cpu_mcores", "memory_mib"):
        _number(limits[key], 1)
    _number(limits["reserve_percent"], 1, 99)
    _number(limits["regression_percent"], 0, 99)
    _numbers(prices, ("fixed_micros", "storage_micros_gib", "backup_copies", "backup_micros_gib",
                      "egress_micros_gib", "operations_micros_million"))
    for case in _index(data["cases"]).values():
        _numbers(case, (*MATCH, "expected", "offered", "min_rps", "p95_ms", "p99_ms", "max_error_ppm"))
        _number(case["expected"], 1, 999999)
        _number(case["max_error_ppm"], 0, 1000000)
        need(case["offered"] and case["min_rps"] and 0 < case["p95_ms"] <= case["p99_ms"], INVALID)
    return {k: data[k] for k in keys}


def assess(data):
    _shape(data, ("schema", "source", "limits", "prices", "cases", *ARMS), ("revision",))
    need(data["schema"] == SCHEMA and data["source"] in ("fixture", "measured"), INVALID)
    if "revision" in data:
        need(data["source"] == "measured" and type(data["revision"]) is str
             and re.fullmatch(r"[a-f0-9]{64}", data["revision"]), INVALID)
    binding = digest(contract(data))
    limits, prices = data["limits"], data["prices"]
    usable = {k: limits[k] * (100 - limits["reserve_percent"]) // 100 for k in (*PEAK, "disk_mib")}
    cases = _index(data["cases"])
    runs, projection = {}, {}
    for arm in ARMS:
        _shape(data[arm], ("usage", "runs"))
        runs[arm] = _index(data[arm]["runs"])
        need(runs[arm].keys() == cases.keys(), INVALID)
        projection[arm] = _project(data[arm]["usage"], limits, prices)

    flags, pairs = [], []
    for key, case in cases.items():
        pair = dict(id=key)
        for arm in ARMS:
            pair[arm], issues = _measure(case, runs[arm][key], limits)
            flags.extend(dict(id=key, arm=arm, code=code) for code in issues)
        before, after = pair["baseline"], pair["candidate"]
        need(before["queue_start"] == after["queue_start"], INVALID)
        for code in _candidate(case, before, after, limits, usable):
            flags.append(dict(id=key, arm="candidate", code=code))
        pairs.append(pair)
    if projection["candidate"]["peak_mib"] > usable["disk_mib"]:
        flags.append(dict(arm="candidate", code="capacity-disk_mib"))
    if projection["candidate"]["monthly_micros"] > limits["monthly_micros"]:
        flags.append(dict(arm="candidate", code="monthly-budget"))

    delta = None
    if not flags:
        delta = {k: projection["candidate"][k] - projection["baseline"][k]
                 for k in ("peak_mib", "monthly_micros")}
        delta["cases"] = [
            dict(id=p["id"], **{k: p["candidate"][k] - p["baseline"][k]
                                for k in (*LATENCY, "throughput_milli_rps")}) for p in pairs
        ]
    return dict(source=data["source"], revision=data.get("revision"), contract=binding,
                admission=False,
                attention=bool(flags), flags=flags, usable=usable, projection=projection,
                cases=pairs, paired_delta=delta)


def check(root, name):
    return assess(parse(read_local(root, name, 4 * 1024**2).decode("utf-8-sig")))


def command(root, a):
    return check(root, a.input)
