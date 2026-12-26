"""Pair complete benchmark answer sets without invoking a model or changing a policy."""
from statistics import median

import benchmark
from model_policy import EFFORTS
from assurance import document, fields, code
from workspace import need

ERROR = "Check paired model trials"
ARMS = ("baseline", "candidate")
METRICS = ("wall_ms", "tokens", "cost_micros")


def register(sub):
    parser = sub.add_parser("model-trials", allow_abbrev=False,
                            help="Regrade two model/effort combinations on identical tasks")
    parser.add_argument("--input", required=True)


def identity(item):
    fields(item, "provider model effort")
    need(item["effort"] in EFFORTS, ERROR)
    return code(item["provider"]), benchmark.label(item["model"]), code(item["effort"])


def defects(row, answers):
    submitted = {a['id']: a for a in answers}
    failures = set()
    for case, detail in row["details"].items():
        for field, value in detail.items():
            if field in ("missed", "extra"):
                failures.update((case, field, code) for code in value)
            elif value is False:
                if case in row["failures"]:
                    failures.add((case, field))
                elif field == "keep_ok":
                    expected = set(benchmark.CASES[case].recovery[1])
                    got = set(submitted[case]["keep"])
                    failures.update((case, "lost", key) for key in expected - got)
                    failures.update((case, "extra", key) for key in got - expected)
                else:
                    failures.add((case, field, submitted[case][field[:-3]]))
    return failures


def compare(data):
    fields(data, "schema host protocol environment currency routing baseline candidate pairs")
    need(type(data["schema"]) is int and data["schema"] == 1 and type(data["routing"]) is bool
         and type(data["pairs"]) is list and 1 <= len(data["pairs"]) <= 50, ERROR)
    for field in ("host", "protocol", "environment", "currency"):
        code(data[field])
    ids = {arm: identity(data[arm]) for arm in ARMS}
    need(len({tuple(word.casefold() for word in identity) for identity in ids.values()}) == 2, ERROR)
    seen, sources, observations, flags = set(), set(), [], set()
    totals = {arm: {k: [] for k in METRICS} for arm in ARMS}
    for pair in data["pairs"]:
        fields(pair, "trial baseline candidate")
        trial = pair["trial"]
        need(type(trial) is int and 0 < trial <= 999999 and trial not in seen, ERROR)
        seen.add(trial)
        misses, counts = {}, {}
        for arm in ARMS:
            item = pair[arm]
            fields(item, "result wall_ms tokens cost_micros")
            result = benchmark.score(item["result"], data["routing"])
            need(result["model"] == ids[arm][1], ERROR)
            sources.add(result["source"])
            if not result["complete"]:
                flags.add("incomplete")
            misses[arm] = defects(result, item['result']['answers'])
            counts[arm] = dict(answered=result["answered"], failures=len(result["failures"]),
                               deviations=len(misses[arm]))
            for k in METRICS:
                n = item[k]
                if n is not None:
                    need(type(n) is int and (1 if k == "wall_ms" else 0) <= n <= 10**13, ERROR)
                totals[arm][k].append(n)
        extra = sorted(misses["candidate"] - misses["baseline"])
        if extra:
            flags.add("quality-regression")
        observations.append(dict(trial=trial, counts=counts, regressions=extra,
                                 corrected=len(misses["baseline"] - misses["candidate"])))
    need(len(sources) == 1, "Do not mix answer sources")
    source = sources.pop()
    delta = {}
    if not flags:
        for k in METRICS:
            a, b = [totals[arm][k] for arm in ARMS]
            if None not in a + b:
                ds = [right - left for left, right in zip(a, b)]
                delta[k] = dict(pairs=len(ds), median=median(ds), total=sum(ds))
    return dict(source=source, arms=ids, currency=data["currency"], host=data["host"],
                protocol=data["protocol"], environment=data["environment"],
                suite=benchmark.ROUTE_SUITE if data["routing"] else benchmark.SUITE,
                sample=len(seen), small_sample=len(seen) < 5, admission=False,
                complete="incomplete" not in flags, attention=bool(flags), flags=sorted(flags),
                pairs=observations, paired_delta=delta or None,
                quality_clear=all(r["counts"]["candidate"]["deviations"] == 0 for r in observations)
                and not flags, policy_changed=False)


def command(root, a):
    return compare(document(root, a.input))
