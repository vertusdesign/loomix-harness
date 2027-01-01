"""Build a self-contained reference guide from an explicit local design contract."""

import base64
import hashlib
import json
import os
import re
from datetime import date
from html import escape

import tokens
from intake import read_local
from workspace import need, parse, printable, safe


ROLES = {
    "canvas": "Page background",
    "surface": "Raised content",
    "ink": "Main text",
    "muted": "Supporting text",
    "accent": "Actions and focus",
    "hover": "Action on hover",
    "on-accent": "Action label",
    "outline": "Control boundary",
    "success": "Confirmed result",
    "error": "Problem or uncertainty",
}
STATES = {"button": "ready busy done", "field": "label filled error", "notice": "success error"}
SECTIONS = {
    "foundations": "Foundations",
    "components": "Components",
    "patterns": "Patterns",
    "writing": "Writing",
    "platforms": "Platforms",
    "review": "Design review",
    "releases": "Releases",
}
AUDIENCES = {
    "index": ("Overview", "A shared reference", tuple(SECTIONS)),
    "design": ("Designers", "Choose a pattern", ("patterns", "foundations", "components", "platforms", "review")),
    "code": ("Developers", "Implement the contract", ("components", "foundations", "platforms", "review", "releases")),
    "content": ("Content", "Write for each state", ("writing", "patterns", "components", "platforms")),
    "owners": ("Owners", "Plan the rollout", ("releases", "review", "platforms", "components")),
}


def register(sub):
    parser = sub.add_parser("system", allow_abbrev=False, help="Validate or build a design guide")
    parser.add_argument("--input", required=True, help="Project-relative design system JSON")
    target = parser.add_mutually_exclusive_group()
    target.add_argument("--output", help="New project-relative HTML file in an existing directory")
    target.add_argument("--site", help="New directory for a linked overview and four role guides")
    parser.add_argument("--check", action="store_true", help="Check exact output without writing")


def _keys(obj, keys, where):
    need(isinstance(obj, dict) and obj.keys() == set(keys), f"Check required fields in {where}")


def _text(value, where):
    need(isinstance(value, str) and 0 < len(value) <= 640 and value.strip() == value
         and printable(value), f"Expected plain text in {where}")
    return value


def _record(obj, fields, where, other=()):
    _keys(obj, [*fields.split(), *other], where)
    for key in fields.split():
        _text(obj[key], f"{where}.{key}")


def _items(items, where):
    need(isinstance(items, list) and 1 <= len(items) <= 64, f"Expected 1 to 64 items in {where}")
    return items


def _named(data, key, fields, other=()):
    names = set()
    items = _items(data[key], key)
    for i, item in enumerate(items, 1):
        _record(item, fields, f"{key} entry {i}", other)
        name = item["name"].casefold()
        need(name not in names, f"Repeated name in {key}")
        names.add(name)
    return items


def _colors(data):
    _keys(data, ("light", "dark", "body", "space", "radius"), "tokens")
    for key, low, high in (("body", 16, 20), ("space", 4, 12), ("radius", 0, 24)):
        size = data[key]
        need(type(size) is int and low <= size <= high, f"Check the range of tokens.{key}")

    files = {}
    for theme in ("light", "dark"):
        _keys(data[theme], ROLES, f"tokens.{theme}")
        for role, color in data[theme].items():
            need(re.fullmatch("#[a-fA-F0-9]{6}", _text(color, role)),
                 f"Expected a six-digit hex color in {theme}.{role}")
        files[theme + ".json"] = json.dumps({
            name: dict(type="color", value=color) for name, color in data[theme].items()
        })
    pairs = [
        dict(fg=fg, bg=bg, role="ui" if fg == "outline" else "text")
        for fg in ("ink", "muted", "accent", "hover", "success", "error", "outline")
        for bg in ("canvas", "surface")
    ]
    pairs.extend(dict(fg="on-accent", bg=bg, role="text") for bg in ("accent", "hover"))
    spec = dict(themes={"light": "light.json", "dark": "dark.json"}, pairs=pairs)
    return tokens.audit(spec, files.__getitem__)["contrast_checks"]


def _history(data):
    previous = None
    for item in _items(data["releases"], "releases"):
        _record(item, "version date change migration", "releases")
        raw = item["version"]
        part = r"(?:0|[1-9][0-9]{0,8})"
        need(re.fullmatch(rf"{part}\.{part}\.{part}", raw), "Expected a three-part release version")
        version = tuple(map(int, raw.split(".")))
        try:
            day = date.fromisoformat(item["date"])
            need(day.isoformat() == item["date"], "Invalid date")
        except ValueError:
            raise ValueError("Expected a valid release date in YYYY-MM-DD format") from None
        if previous is None:
            need(raw == data["version"], "First release must match the current version")
        else:
            need(version < previous[0] and day <= previous[1], "List releases newest first")
        previous = version, day


def validate(data):
    _record(data, "name purpose owner version governance", "system",
            ("schema", "tokens", "components", "patterns", "writing", "platforms", "qa", "releases"))
    need(type(data["schema"]) is int and data["schema"] == 1, "Expected system schema 1")
    _history(data)
    ids = set()
    for item in _named(data, "components", "name id kind status use avoid access", ("states",)):
        key, kind = item["id"], item["kind"]
        need(re.fullmatch(r"[a-z][a-z0-9-]{0,47}", key) and key not in ids,
             "Expected a unique lower-case component ID")
        ids.add(key)
        need(kind in STATES or kind == "reference", "Choose button, field, notice or reference")
        need(item["status"] in ("stable", "trial", "retiring"), "Check component status")
        if kind == "reference":
            states = item["states"]
            need(isinstance(states, dict) and 1 <= len(states) <= 64, "Describe reference states")
            names = set()
            for name, description in states.items():
                key = _text(name, "state label").casefold()
                need(key not in names and len(key) <= 80, "Use distinct, short state names")
                names.add(key)
                _text(description, "state description")
        else:
            _record(item["states"], STATES[kind], f"{kind} states")
    for pattern in _named(data, "patterns", "name when recovery", ("steps", "components")):
        refs = _items(pattern["components"], "pattern components")
        need(all(isinstance(ref, str) and ref in ids for ref in refs)
             and len(set(refs)) == len(refs), "Use distinct existing components per pattern")
        for step in _items(pattern["steps"], "pattern steps"):
            _text(step, "pattern steps")
    _record(data["writing"], "naming do avoid localization", "writing")
    _named(data, "platforms", "name adapt verify")
    for task in _items(data["qa"], "qa"):
        _text(task, "qa")
    return _colors(data["tokens"])


def _path(root, name, extension):
    need(isinstance(name, str) and len(name) <= 1024 and name.count("/") < 32
         and name.endswith(extension)
         and all(re.fullmatch(r"[a-zA-Z0-9_-][a-zA-Z0-9_.-]{0,126}(?<!\.)", part)
                 and not re.fullmatch(r"(?i:con|nul|aux|prn|com[0-9]|lpt[0-9])", part.split(".")[0])
                 for part in name.split("/")), f"Choose a project-relative {extension} path")
    return safe(root, name)


def _site(root, name, data, count, check):
    need(isinstance(name, str) and re.fullmatch(r"[A-Za-z0-9_/-]{1,256}", name),
         "Choose a simple project-relative directory")
    directory = _path(root, name + "/index.html", ".html").parent
    pages = {key + ".html": _render(data, key).encode("utf8") for key in AUDIENCES}
    if check:
        need(directory.is_dir() and {p.name for p in directory.iterdir()} == set(pages),
             "Check the exact site inventory")
        for filename, content in pages.items():
            need(read_local(root, name + "/" + filename, len(content)) == content,
                 "The site differs from the current build")
    else:
        need(directory.parent.is_dir() and not directory.exists(), "Choose a new site directory")
        directory.mkdir()
        # Publish the entry point last. Preserve a partial directory for inspection on interruption.
        for filename in sorted(pages, key=lambda f: f == "index.html"):
            with safe(directory, filename).open("xb") as stream:
                stream.write(pages[filename])
                stream.flush()
                os.fsync(stream.fileno())
    return dict(status="current" if check else "created", version=data["version"],
                components=len(data["components"]), contrast_checks=count,
                pages={k: hashlib.sha256(v).hexdigest() for k, v in pages.items()})


def command(root, a):
    site = getattr(a, "site", None)
    need(not a.check or a.output is not None or site is not None, "Pass --output or --site with --check")
    _path(root, a.input, ".json")
    try:
        data = parse(read_local(root, a.input, 1024 * 1024).decode("utf-8-sig"))
    except (OSError, ValueError, RecursionError):
        raise ValueError("Check the UTF-8 input, duplicate keys and 1 MiB size limit") from None
    count = validate(data)
    if site is not None:
        return _site(root, site, _escaped(data), count, a.check)
    content = _render(_escaped(data)).encode("utf8")
    status = "validated"
    if a.output is not None:
        path = _path(root, a.output, ".html")
        if a.check:
            try:
                current = read_local(root, a.output, len(content))
            except (OSError, ValueError):
                raise ValueError("Missing, unsafe or outdated design guide") from None
            need(current == content, "Design guide differs from the current build")
            status = "current"
        else:
            need(path.parent.is_dir(), "Choose an existing output directory")
            try:
                with path.open("xb") as stream:
                    stream.write(content)
                    stream.flush()
                    os.fsync(stream.fileno())
            except FileExistsError:
                raise ValueError("Output exists. Use --check or choose a new file") from None
            status = "created"
    return dict(status=status, version=data["version"], components=len(data["components"]),
                contrast_checks=count, sha256=hashlib.sha256(content).hexdigest())


def _escaped(value):
    # Validation closes every object and restricts CSS values, selectors and IDs.
    # Escape all strings once for both HTML text and double-quoted attributes.
    if isinstance(value, dict):
        return {key: _escaped(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_escaped(item) for item in value]
    return escape(value) if isinstance(value, str) else value


def _sample(item):
    state = item["states"]
    key = item["id"]
    if item["kind"] == "reference":
        rows = "".join(f"<dt><strong>{escape(name)}</strong></dt><dd>{value}</dd>"
                       for name, value in sorted(state.items()))
        return f"<dl>{rows}</dl>"
    if item["kind"] == "button":
        return f"""<button type="button" popovertarget="result-{key}">{state['ready']}</button>
<button type="button" disabled>{state['busy']}</button>
<div id="result-{key}" popover>
  <p role="status">{state['done']}</p>
  <button type="button" popovertarget="result-{key}" popovertargetaction="hide">Close example</button>
</div>"""
    if item["kind"] == "field":
        return f"""<div class="field">
  <label for="input-{key}">{state['label']} (required)</label>
  <input id="input-{key}" required dir="auto" autocomplete="off"
    value="{state['filled']}" aria-describedby="help-{key}">
  <span id="help-{key}" aria-live="polite"><span class="error">{state['error']}</span></span>
</div>"""
    return f"""<p class="notice success"><strong>Success</strong> {state['success']}</p>
<p class="notice error"><strong>Error</strong> {state['error']}</p>"""


def _code(title, code):
    return f"<details><summary>{title}</summary><pre><code>{escape(code)}</code></pre></details>"


def _contrast(good, bad):
    return f"""<div class="compare">
<p><strong class="success">Do</strong>{good}</p>
<p><strong class="error">Avoid</strong>{bad}</p></div>"""


def _component(item):
    demo = _sample(item)
    hint = {
        "button": "Activate the first button to see the result. The second shows the busy state.",
        "field": "Clear the example to reveal its error. Enter a value to clear the error.",
        "notice": "Compare a confirmed outcome with a problem.",
        "reference": "State reference. Verify the actual control on each target platform.",
    }[item["kind"]]
    snippet = "" if item["kind"] == "reference" else _code("Example HTML", demo)
    if item["kind"] == "field":
        snippet += _code("Validation CSS", ".field input:valid + span .error { display: none; }")
    return f"""<article id="component-{item['id']}">
<div class="line"><h3>{item['name']}</h3><span class="tag">{item['status']}</span></div>
<p class="muted">{hint}</p>
<div class="preview">{demo}</div>
{snippet}
{_contrast(item['use'], item['avoid'])}
<p><strong>Accessibility</strong> {item['access']}</p></article>"""


def _variables(values, theme):
    return "\n".join(f"  --{role}: {values[theme][role]};" for role in ROLES)


def _foundations(values, variables):
    chips = "".join(
        f"""<li><strong>{meaning}</strong><code>--{role}</code>
<div class="swatches"><span class="chip-{role}"></span><code class="light">{values['light'][role]}</code>
<code class="dark">{values['dark'][role]}</code></div></li>"""
        for role, meaning in ROLES.items()
    )
    return f"""<p class="intro">Switch the theme to inspect the active values. Use the same role across states.</p>
<ul class="palette">{chips}</ul>
<div class="metrics">
<div><strong>Body text</strong><span class="type">Aa 09</span><code>--body · {values['body']}px base</code></div>
<div><strong>Spacing</strong><span class="spaces"></span><code>--space · {values['space']}px</code></div>
<div><strong>Corners</strong><span class="corner"></span><code>--radius · {values['radius']}px</code></div>
</div>{_code("Theme variables in CSS", variables)}"""


def _pattern(item, names):
    links = "".join(f'<a href="#component-{key}">{names[key]}</a>' for key in item["components"])
    steps = "".join(f"<li>{step}</li>" for step in item["steps"])
    return f"""<article><h3>{item['name']}</h3><p>{item['when']}</p><ol>{steps}</ol>
<p><strong>Recovery</strong> {item['recovery']}</p><div class="links">{links}</div></article>"""


def _sections(data, variables):
    names = {item["id"]: item["name"] for item in data["components"]}
    copy = data["writing"]
    yield _foundations(data["tokens"], variables)
    yield ('<p class="intro">These examples run locally. Nothing is saved or sent.</p>'
           + "".join(_component(item) for item in data["components"]))
    yield "".join(_pattern(item, names) for item in data["patterns"])
    yield f"""<article><h3>Naming and tone</h3><p>{copy['naming']}</p>
{_contrast(copy['do'], copy['avoid'])}
<h3>Across languages</h3><p>{copy['localization']}</p></article>"""
    yield '<div class="platforms">' + "".join(
        f"""<article><h3>{item['name']}</h3><p>{item['adapt']}</p>
<p><strong>Check</strong> {item['verify']}</p></article>"""
        for item in data["platforms"]
    ) + "</div>"
    checks = "".join(f"<li>{step}</li>" for step in data["qa"])
    yield f"""<article><h3>Before release</h3><ul>{checks}</ul>
<h3>Proposing changes</h3><p>{data['governance']}</p>
<p><strong>Owner</strong> {data['owner']}</p></article>"""
    yield "".join(
        f"""<article><div class="line"><h3>v{item['version']}</h3><time>{item['date']}</time></div>
<p>{item['change']}</p><p><strong>Migration</strong> {item['migration']}</p></article>"""
        for item in data["releases"]
    )


def _audience(data, key):
    """Compose each reading path from the same escaped system contract."""
    if key == "index":
        return ""
    rows = []
    for c in data["components"]:
        ref = f'<a href="#component-{c["id"]}">{c["name"]}</a>'
        if key == "content":
            body = "<dl>" + "".join(
                f"<dt><strong>{escape(s)}</strong></dt><dd>{v}</dd>" for s, v in c["states"].items()
            ) + "</dl>"
        elif key == "design":
            body = f'<p>{c["use"]}</p><p class="muted">Avoid · {c["avoid"]}</p>'
        elif key == "code":
            body = f'<code>{c["id"]}</code><p>{c["access"]}</p>'
        else:
            patterns = [p["name"] for p in data["patterns"] if c["id"] in p["components"]]
            body = f'<p><strong>{c["status"].title()}</strong> · {", ".join(patterns) or "No linked pattern"}</p>'
        rows.append(f'<li>{ref}{body}</li>')
    intro = {"content": data["writing"]["localization"], "owners": data["governance"],
             "code": "Check the ID, behavior and accessible name before binding each control.",
             "design": "Compare the intended use of each control before introducing another variant."}
    return (f'<section><h2>{AUDIENCES[key][1]}</h2><p class="intro">{intro[key]}</p>'
            f'<ul class="decisions">{"".join(rows)}</ul></section>')


def _render(data, audience=None):
    t = data["tokens"]
    variables = f""":root {{
  --body: {t['body'] / 16}rem;
  --space: {t['space']}px;
  --radius: {t['radius']}px;
{_variables(t, 'light')}
}}
#night:checked ~ .page {{
  color-scheme: dark;
{_variables(t, 'dark')}
}}"""
    swatches = "\n".join(f".chip-{role} {{ background: var(--{role}); }}" for role in ROLES)
    css = f"\n{variables}\n{swatches}\n{STYLE}\n"
    signature = base64.b64encode(hashlib.sha256(css.encode("utf8")).digest()).decode("ascii")
    label, _, order = AUDIENCES[audience or "index"]
    tabs = ""
    if audience:
        links = "".join(
            f'<a href="{k}.html"' + (' aria-current="page"' if k == audience else "") + f'>{item[0]}</a>'
            for k, item in AUDIENCES.items())
        tabs = f'<div class="wrap audiences" role="navigation" aria-label="Guides">{links}</div>'
    nav = "".join(f'<a href="#{key}">{SECTIONS[key]}</a>' for key in order)
    contents = dict(zip(SECTIONS, _sections(data, variables)))
    sections = "".join(
        f'<section id="{key}"><h2>{SECTIONS[key]}</h2>{contents[key]}</section>\n'
        for key in order
    )
    title = f"{data['name']} · {label}" if audience else data["name"]
    version_link = "index.html#releases" if "releases" not in order else "#releases"
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'sha256-{signature}'; base-uri 'none'; form-action 'none'">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title} · Design system v{data['version']}</title>
<style>{css}</style>
</head>
<body>
<a class="skip" href="#main">Skip to content</a>
<input type="checkbox" id="night" class="visually-hidden" autocomplete="off">
<div id="top" class="page">
<header><div class="wrap line">
<div class="brand"><span aria-hidden="true"></span>Design system</div>
<label for="night" class="switch">Dark theme</label>
</div></header>
{tabs}
<div class="wrap layout">
<nav aria-label="Sections">{nav}</nav>
<main id="main" tabindex="-1">
<div class="cover">
<div><a href="{version_link}">Version {data['version']}</a>
<h1>{data['name']}</h1><p>{data['purpose']}</p></div>
<svg aria-hidden="true" viewBox="0 0 300 300" fill="currentColor">
<path opacity=".28" d="M0 0h150v150A150 150 0 0 1 0 0M150 150h150v150a150 150 0 0 1-150-150"/>
<circle cx="225" cy="75" r="75" opacity=".75"/>
<path d="M0 300a150 150 0 0 1 150-150v150z"/>
<path fill="none" stroke="currentColor" stroke-width="5" d="M0 0a150 150 0 0 0 150 150M30 0a120 120 0 0 0 120 120M60 0a90 90 0 0 0 90 90M90 0a60 60 0 0 0 60 60M120 0a30 30 0 0 0 30 30"/>
</svg></div>
{_audience(data, audience or "index")}{sections}
<footer><a href="#top">Back to top</a></footer>
</main>
</div></div>
</body>
</html>
"""


STYLE = """
* { box-sizing: border-box; }
body, h1, h2, h3, p, ul, ol, pre { margin: 0; }
body { font: var(--body)/1.55 system-ui, sans-serif; overflow-wrap: anywhere; }
.page { min-height: 100vh; background: var(--canvas); color: var(--ink); }
.wrap { width: min(94%, 78rem); margin-inline: auto; }
.audiences { display: flex; flex-wrap: wrap; gap: .25em 1.5em; padding-block: .75rem; }
.audiences a { display: inline-block; padding: .55rem .2rem; text-decoration: none; }
.audiences a[aria-current], .audiences a:hover { text-decoration: underline; text-decoration-thickness: .18em; }
.decisions { padding: 0; list-style: none; display: grid; gap: 1rem;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 20rem), 1fr)); }
.decisions li { padding: 1.35rem; background: var(--surface); border-radius: 1rem; }
.decisions li > a { display: block; margin-bottom: .7rem; font-size: 1.12em; }
.decisions dd { margin: .15rem 0 1rem; }
.decisions p + p { margin-top: .7rem; }
header { background: var(--surface); border-bottom: 1px solid var(--canvas); }
header .wrap { padding-block: .85rem; }
.line, .brand, .switch, .links, .preview, .swatches {
  display: flex; align-items: center; gap: .75rem; flex-wrap: wrap;
}
.line { justify-content: space-between; }
.brand { font-weight: 740; letter-spacing: -.03em; font-size: 1.15rem; }
.brand span { width: 1.5rem; height: 1.5rem; background: var(--accent); border-radius: 50% 0; }
.switch { cursor: pointer; min-height: 2.75rem; font-weight: 600; font-size: .94rem; }
.switch::before { content: ""; width: 2.4rem; height: 1.4rem; border-radius: 1rem;
  border: 1px solid var(--outline); background: radial-gradient(circle at 29%, var(--ink) .4rem, transparent .44rem); }
#night:checked ~ .page .switch::before {
  background: radial-gradient(circle at 71%, var(--on-accent) .4rem, var(--accent) .44rem);
}
.dark, #night:checked ~ .page .light { display: none; }
#night:checked ~ .page .dark { display: inline; }
.skip, .visually-hidden { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); }
.skip:focus { clip-path: none; width: auto; height: auto; inset: 1rem auto auto 1rem; z-index: 2;
  padding: 1rem; background: var(--surface); }
:focus-visible, #night:focus-visible ~ .page .switch { outline: 3px solid var(--accent); outline-offset: 4px; }
.layout { display: grid; grid-template-columns: 12rem minmax(0, 1fr); gap: 3rem; padding-block: 2.25rem; }
nav { display: grid; align-self: start; position: sticky; top: 1rem; max-height: calc(100vh - 2rem);
  overflow: auto; padding: .45rem; gap: .25rem; counter-reset: topic; }
a { color: var(--accent); text-underline-offset: .25em; font-weight: 620; }
a:hover { color: var(--hover); }
nav a { padding: .65rem .25rem; color: var(--ink); text-decoration: none; }
nav a::before { counter-increment: topic; content: counter(topic, decimal-leading-zero);
  color: var(--muted); font: .8rem monospace; margin-inline-end: .8rem; }
nav a:hover { text-decoration: underline; }
main, .cover > *, .platforms > *, .field { min-width: 0; }
.cover { display: grid; grid-template-columns: minmax(0, 1fr) 29%; align-items: center;
  gap: 6%; background: var(--accent); color: var(--on-accent); border-radius: 1.25rem;
  padding: clamp(1.35rem, 4vw, 3.5rem); }
.cover a { color: inherit; font: .95rem monospace; }
.cover a:focus-visible { outline-color: currentColor; }
.cover p { font-size: 1.12em; max-width: 44ch; }
svg { width: 100%; }
h1, h2, h3 { letter-spacing: -.04em; line-height: 1.12; }
h1 { font-size: clamp(2.5rem, 6vw, 5.5rem); margin-block: .18em .25em; letter-spacing: -.065em; }
h2 { font-size: clamp(1.8rem, 3.5vw, 2.55rem); margin-bottom: 1.2rem; }
h3 { font-size: 1.34em; }
section, article { scroll-margin-top: 1rem; }
section { margin-top: clamp(2.5rem, 6vw, 5rem); }
.intro, .muted, time, .palette code { color: var(--muted); }
.intro { margin-block: -.45rem 1.3rem; }
.palette, .metrics, .compare, .platforms { display: grid; gap: 1rem; padding: 0; }
.palette { list-style: none; grid-template-columns: repeat(auto-fit, minmax(min(100%, 11rem), 1fr)); }
.metrics { grid-template-columns: repeat(auto-fit, minmax(min(100%, 14rem), 1fr)); margin-block: 1rem; }
.palette li, .metrics div, article {
  border-radius: 1rem; background: var(--surface); padding: 1.2rem;
}
.palette li, .metrics div { display: flex; flex-direction: column; gap: .2rem; }
.swatches { margin-top: auto; padding-top: .8rem; }
.swatches span { width: 2.4rem; height: 2.4rem; border: 1px solid var(--outline); border-radius: 50%; }
code { font: .92rem/1.6 ui-monospace, monospace; }
.metrics span { display: block; min-height: 3rem; max-width: 100%; width: 6rem; margin-block: .5rem; }
.type { font-size: 1.8rem; font-weight: 600; }
.spaces { background: repeating-linear-gradient(90deg, var(--accent) 0 var(--space), transparent var(--space) calc(2 * var(--space))); }
.corner { border-radius: var(--radius); background: var(--accent); }
details { padding-block: .25rem; }
summary { color: var(--accent); font-weight: 620; cursor: pointer; padding-block: .7rem; }
pre { white-space: pre-wrap; overflow-wrap: anywhere; background: var(--canvas); padding: .7rem; }
article { padding: clamp(1rem, 3vw, 2rem); }
article + article { margin-top: 1rem; }
article > :not(:first-child, details) { margin-top: 1rem; }
article p, article li { max-width: 68ch; }
.tag { color: var(--accent); border: 1px solid currentColor; border-radius: 2rem;
  padding: .2rem .75rem; font-size: .875em; text-transform: capitalize; }
.preview { background: var(--canvas); padding: clamp(1rem, 3vw, 2rem); border-radius: var(--radius);
  gap: calc(2 * var(--space)); justify-content: center; }
button, .field input { min-height: 2.8rem; padding: .65rem 1.1rem; max-width: 100%;
  font: inherit; border-radius: var(--radius); border: 1px solid var(--outline); }
button { background: var(--accent); color: var(--on-accent); font-weight: 650;
  border-color: transparent; cursor: pointer; overflow-wrap: anywhere; }
button:not(:disabled):hover { background: var(--hover); }
button:disabled { cursor: default; color: var(--muted); border-color: var(--outline); background: var(--surface); }
[popover] { max-width: 90vw; padding: 2rem; color: var(--ink); background: var(--surface);
  border: 1px solid var(--outline); border-radius: var(--radius); }
[popover]::backdrop { background: rgb(0 0 0 / 35%); }
[popover] p { margin-bottom: 1rem; }
.field { width: min(100%, 24rem); }
.field input { display: block; margin-block: .4rem; width: 100%; background: var(--surface); color: var(--ink); }
.field input:invalid { border-color: var(--error); }
.field input:valid + span .error { display: none; }
.success { color: var(--success); }
.error { color: var(--error); }
.notice { width: 100%; border-inline-start: .25rem solid currentColor; padding-inline-start: 1rem; }
.notice strong, .compare strong { display: block; margin-bottom: .35rem; }
.compare, .platforms { grid-template-columns: repeat(auto-fit, minmax(min(100%, 18rem), 1fr)); }
.compare p { padding: 1rem; background: var(--canvas); border-radius: var(--radius); }
.platforms article { margin: 0; }
article li + li, .links { margin-top: .6rem; }
ul, ol { padding-inline-start: 1.4rem; }
.links a, footer a { display: inline-block; padding-block: .6rem; }
footer { padding-block: 2rem; }
@media (max-width: 58rem) {
  .layout { display: block; padding-block: 1rem; }
  nav { position: static; display: flex; flex-wrap: wrap; gap: 0 1rem; max-height: none; margin-bottom: 1rem; }
  nav a::before { content: none; }
}
@media (max-width: 34rem) {
  .wrap { width: 90%; }
  .cover { display: block; }
  svg { display: none; }
  nav { padding-inline: 0; overflow: visible; }
  header .wrap { gap: .2rem 1rem; }
}
@media (forced-colors: active) {
  .switch::before { content: ""; border: 2px solid ButtonText; }
  #night:checked ~ .page .switch::before { border-inline-end: 1.1rem solid ButtonText; }
  .swatches span { forced-color-adjust: none; }
}
@media print {
  header, nav, footer, .skip, .visually-hidden { display: none; }
  .layout { display: block; }
  h2, h3 { break-after: avoid; }
  .preview, .palette li { break-inside: avoid; }
}
"""
