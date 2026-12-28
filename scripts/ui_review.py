"""Check de-identified UI observations against an independent local test plan."""

from math import isfinite
import re

from intake import read_local
import tokens
from workspace import need, parse


def register(sub):
    audit = sub.add_parser("render-audit", allow_abbrev=False, help="Compare measured UI states with semantic colors")
    audit.add_argument("--system", help="Also compare the contract with an exported Loomix system JSON")
    audit.add_argument("--baseline", help="Prior complete render packet used for planning")
    audit.add_argument("--token-only", action="store_true",
                       help="Confirm reviewed complete dependency map and color-only changes for planning")
    stress = sub.add_parser("ui-stress", allow_abbrev=False, help="Exercise adverse content, loading and gestures")
    for p in (audit, stress):
        p.add_argument("--input", required=True, help="Local project-relative JSON")
        p.add_argument("--plan", action="store_true", help="List required observations without a result")


def _fields(obj, names):
    need(type(obj) is dict and obj.keys() == set(names.split()), "Check UI packet fields")


def _key(s):
    need(type(s) is str and re.fullmatch("[a-z0-9][a-z0-9.-]{0,63}", s), "Use opaque public IDs")
    return s


def _n(x, lo=0, hi=100000):
    need(type(x) in (int, float) and lo <= x <= hi and isfinite(x), "Check UI number")
    return x


def _rows(seq, minimum=1, maximum=256):
    need(type(seq) is list and minimum <= len(seq) <= maximum, "Check UI list size")
    return seq


def _color(s):
    need(type(s) is str and len(s) <= 48, "Use sRGB colors")
    return tokens._color(s)


def _public_header(data):
    for key in ("revision", "renderer"):
        _key(data[key])
    need(type(data["observations"]) is dict, "Expected indexed observations")


def _catalog(data):
    _fields(data, "revision renderer layout colors cases observations")
    _public_header(data)
    _key(data["layout"])
    colors = data["colors"]
    need(type(colors) is dict and 1 <= len(colors) <= 24, "Expected themes")
    for name, theme in colors.items():
        _key(name)
        need(type(theme) is dict and 1 <= len(theme) <= 512, "Check theme")
        for key, color in theme.items():
            _key(key)
            _color(color)
    cases = {}
    for case in _rows(data["cases"]):
        _fields(case, "id component state theme width role foreground background")
        for key in ("id", "component", "state", "theme", "foreground", "background"):
            _key(case[key])
        need(type(case["width"]) is int and 1 <= case["width"] <= 32768 and case["role"] in tokens.THRESHOLDS,
             "Check width and contrast role")
        need(case["id"] not in cases and
             {case["foreground"], case["background"]} <= colors[case["theme"]].keys(), "Check case tokens")
        cases[case["id"]] = case
    need(data["observations"].keys() <= cases.keys(), "Unexpected observation")
    return cases


def _render_findings(case, expected, sample):
    if sample is None:
        return ["missing-observation"], None
    _fields(sample, "component state theme width method foreground backgrounds font_px weight visible")
    need(type(sample["width"]) is int and type(sample["visible"]) is bool, "Check render state")
    if any(case[k] != sample[k] for k in ("component", "state", "theme", "width")):
        return ["wrong-state-or-viewport"], None
    need(sample["method"] in ("computed", "pixels", "native", "unknown"), "Check measurement")
    issues = [] if sample["visible"] else ["not-visible"]
    if sample["method"] == "unknown":
        return issues + ["manual-background"], None
    fg = _color(sample["foreground"])
    if fg != _color(expected[case["foreground"]]):
        issues.append("foreground-token-drift")
    backgrounds = [_color(x) for x in _rows(sample["backgrounds"], 1, 64)]
    if any(bg[3] != 1 for bg in backgrounds):
        return issues + ["manual-background"], None
    if any(bg != _color(expected[case["background"]]) for bg in backgrounds):
        issues.append("background-token-drift")
    role = case["role"]
    if role != "ui":
        size, weight = _n(sample["font_px"], 1), _n(sample["weight"], 1, 1000)
    if role.startswith("large-text"):
        if size < 24 and not (weight >= 700 and size >= 14 * 4 / 3):
            issues.append("large-text-size-unconfirmed")
            role = role.replace("large-", "")
    ratios = []
    for bg in backgrounds:
        a, b = sorted((tokens._luminance(tokens._over(fg, bg)), tokens._luminance(bg)))
        ratios.append((b + .05) / (a + .05))
    if min(ratios) < tokens.THRESHOLDS[role]:
        issues.append("contrast")
    return issues, min(ratios)


def _inspect(data, cases):
    readings, issues = {}, {}
    for key, case in cases.items():
        flags, worst = _render_findings(case, data["colors"][case["theme"]], data["observations"].get(key))
        if flags:
            issues[key] = flags
        readings[key] = dict(component=case["component"], state=case["state"], theme=case["theme"],
                             width=case["width"], tokens=[case["foreground"], case["background"]],
                             minimum_ratio=worst)
    return readings, issues


def _measurements(data, cases, old, confirmed):
    # This narrows future capture work only. It never supplies an observation to an audit.
    if old is None or not confirmed:
        return list(cases), "full-map"
    previous = _catalog(old)
    if (previous != cases or any(old[k] != data[k] for k in ("renderer", "layout"))
            or _inspect(old, previous)[1]):
        return list(cases), "changed-map-environment-or-incomplete-baseline"
    def palette(packet):
        return {(t, k): _color(v) for t, row in packet["colors"].items() for k, v in row.items()}
    before, after = palette(old), palette(data)
    changes = {name for name in before if before[name] != after.get(name)}
    consumers = {(c["theme"], c[k]) for c in cases.values() for k in ("foreground", "background")}
    if before.keys() != after.keys() or not changes or changes - consumers:
        return list(cases), "unconfirmed-color-scope"
    return [key for key, c in cases.items() if any((c["theme"], c[k]) in changes
            for k in ("foreground", "background"))], "reviewed-color-consumers"


def audit(data, *, system=None, baseline=None, confirmed=False, plan=False):
    cases = _catalog(data)
    need(not confirmed or baseline is not None, "Supply the reviewed baseline")
    need(plan or (not confirmed and baseline is None), "Use --plan to scope future observations")
    if system is not None:
        import design_system
        design_system.validate(system)
        components = {c["id"] for c in system["components"]}
        for case in cases.values():
            need(case["component"] in components, "Unknown component")
            theme = case["theme"]
            for name in (case["foreground"], case["background"]):
                need(_color(data["colors"][theme][name]) == _color(system["tokens"][theme][name]),
                     "Expected colors disagree with the design system")
    if plan:
        ids, reason = _measurements(data, cases, baseline, confirmed)
        return dict(status="plan", capture=ids, reason=reason, authorizes_action=False)
    results, issues = _inspect(data, cases)
    return dict(revision=data["revision"], renderer=data["renderer"], required=len(cases), results=results,
                attention=issues, status="open" if issues else "reviewed-samples", authorizes_action=False)


CONTENT = ("longest-label", "unbroken", "empty", "large-number")
GESTURES = ("reverse", "release", "recapture", "escape")


def _scenarios(data):
    _fields(data, "revision renderer component width profiles frame_budget_ms tolerance_px outcomes observations")
    _public_header(data)
    _key(data["component"])
    need(type(data["width"]) is int and 1 <= data["width"] <= 32768, "Check viewport")
    _n(data["tolerance_px"], 0, 4)
    _n(data["frame_budget_ms"], 1, 100)
    groups = _rows(data["profiles"], 1, 3)
    need(len(set(groups)) == len(groups) and set(groups) <= {"content", "gesture", "loading"}, "Check profiles")
    actions = set(GESTURES) if "gesture" in groups else set()
    if "loading" in groups:
        actions.add("late-data")
    if "content" in groups:
        actions.add("content")
    need(type(data["outcomes"]) is dict and actions <= data["outcomes"].keys(), "Check expected outcomes")
    for outcome in data["outcomes"].values():
        _fields(outcome, "focus state")
        _key(outcome["focus"])
        _key(outcome["state"])
    cases = {}
    if "content" in groups:
        cases.update({name: "content" for name in CONTENT})
    if "loading" in groups:
        cases["late-data"] = "late-data"
    if "gesture" in groups:
        for motion in ("normal", "reduced"):
            for when in ("early", "middle", "late"):
                for action in GESTURES:
                    cases["/".join((motion, when, action))] = action
    overrides = {key for key, action in cases.items() if action in GESTURES}
    need(data["outcomes"].keys() <= actions | overrides, "Unknown gesture outcome")
    need(data["observations"].keys() <= cases.keys(), "Unexpected stress observation")
    return cases


def _stress_findings(data, key, action, row):
    gesture = action in GESTURES
    fields = "width focus state visible hit overflow_px"
    if gesture:
        fields += " before_px after_px frames_ms reduced_respected"
    if action == "late-data":
        fields += " pointer before_rect after_rect same_target"
    _fields(row, fields)
    need(type(row["width"]) is int and type(row["visible"]) is bool and type(row["hit"]) is bool,
         "Check geometry")
    expected = data["outcomes"].get(key, data["outcomes"][action])
    flags = [k for k in ("focus", "state") if _key(row[k]) != expected[k]]
    if row["width"] != data["width"]:
        flags.append("wrong-width")
    if not row["visible"] or not row["hit"]:
        flags.append("unreachable")
    if _n(row["overflow_px"]):
        flags.append("overflow")
    if gesture:
        before = _n(row["before_px"], -100000)
        after = _n(row["after_px"], -100000)
        need(type(row["reduced_respected"]) is bool, "Check reduced-motion evidence")
        if abs(before - after) > data["tolerance_px"]:
            flags.append("jump-at-interruption")
        if key.startswith("reduced/") and not row["reduced_respected"]:
            flags.append("reduced-motion")
        times = [_n(x, .001) for x in _rows(row["frames_ms"], 1, 512)]
        if max(times) > data["frame_budget_ms"]:
            flags.append("frame-over-budget")
    elif action == "late-data":
        need(type(row["same_target"]) is bool, "Check target")
        x, y = [_n(n) for n in _rows(row["pointer"], 2, 2)]
        def inside(rect):
            left, top, width, height = [_n(n, -100000) for n in _rows(rect, 4, 4)]
            need(width > 0 and height > 0, "Empty target")
            return left <= x < left + width and top <= y < top + height
        if not all([inside(row["before_rect"]), inside(row["after_rect"]), x < row["width"], row["same_target"]]):
            flags.append("target-shift")
    return flags


def stress(data, plan=False):
    cases = _scenarios(data)
    if plan:
        return dict(status="plan", required=list(cases), outcomes=data["outcomes"], authorizes_action=False)
    attention = {}
    for name, action in cases.items():
        observations = data["observations"]
        flags = (_stress_findings(data, name, action, observations[name]) if name in observations
                 else ["missing-observation"])
        if flags:
            attention[name] = flags
    return dict(revision=data["revision"], renderer=data["renderer"], component=data["component"],
                required=len(cases), observed=len(data["observations"]), attention=attention,
                status="open" if attention else "reviewed-samples", authorizes_action=False)


def command(root, a):
    def read(name):
        packet = parse(read_local(root, name, 1024 * 1024).decode("utf-8-sig"))
        need(type(packet) is dict, "Expected a UI object")
        return packet
    data = read(a.input)
    if a.command == "ui-stress":
        return stress(data, a.plan)
    return audit(data, system=read(a.system) if a.system is not None else None,
                 baseline=read(a.baseline) if a.baseline is not None else None,
                 confirmed=a.token_only, plan=a.plan)
