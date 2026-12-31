"""Path-only inventory. Signals select obligations, never shell commands."""
from pathlib import PurePosixPath

LEVELS = ("light", "standard", "strict", "critical", "release")
# minimum, verification task, commonly useful tools (optional)
CATALOG = {
    "custom": ("standard", "Document a real input, expected output and recovery.", []),
    "docs": ("light", "Check claims, links, terminology and examples.", []),
    "python": ("standard", "Run isolated project tests with the pinned interpreter.", ["python"]),
    "web": ("standard", "Exercise layout, keyboard, loading, failed fetch and refresh.", []),
    "node": ("standard", "Check declared scripts, lockfile and generated bundle.", ["node"]),
    "media": ("standard", "Inspect packaged assets, missing resources, reduced motion and contrast.", []),
    "localization": ("standard", "Verify keys, placeholders, numbers, plurals and longest locale.", []),
    "macos": ("strict", "Exercise permissions, window focus, multiple displays and signing scope.", ["xcodebuild"]),
    "swiftpm": ("standard", "Check products and destinations with SwiftPM.", ["swift"]),
    "xcode": ("standard", "Confirm scheme, SDK, simulator and archive target.", ["xcodebuild"]),
    "mobile": ("strict", "Exercise device lifecycle, permissions, offline resume and orientation.", []),
    "ios": ("strict", "Check device family, entitlements, simulator and physical build separately.", ["xcodebuild"]),
    "android": ("strict", "Check API range, build variants, packaged resources and resume.", ["java"]),
    "wff": ("strict", "Compare generator, packaged XML, variants, active and ambient renders.", []),
    "php": ("standard", "Check PHP version, extensions, permissions and template escaping.", ["php"]),
    "windows": ("standard", "Check paths, scaling, file locks, subprocess cleanup and encoding.", []),
    "linux": ("standard", "Check file modes, service user, paths and clean shutdown.", []),
    "desktop": ("standard", "Test focus, settings persistence, close during work and DPI.", []),
    "backend": ("strict", "Check contracts, denied operations, retries and concurrent writers.", []),
    "stateful": ("strict", "Check history, transitions, dead ends and all adjacent pairs.", []),
    "automation": ("strict", "Simulate deadlines, overlapping jobs, cancellation and restart.", []),
    "data": ("strict", "Compare independent totals, malformed input, duplicates and partial batches.", []),
    "persistence": ("strict", "Interrupt writes and reopen the same store. Protect adjacent records.", []),
    "delivery": ("critical", "Simulate lost receipt and reconcile before any retry.", []),
    "migration": ("critical", "Verify backups, schema, counts, IDs and restoration on fixtures.", []),
    "payments": ("critical", "Simulate duplicate requests, reconciliation and compensation.", []),
    "destructive": ("critical", "Prove scope and recovery before any irreversible operation.", []),
    "native": ("strict", "Retain the repository's own acceptance and exact-version verification.", []),
}
LANG = {".swift":"Swift", ".m":"Objective-C", ".mm":"Objective-C++", ".py":"Python",
        ".js":"JavaScript", ".mjs":"JavaScript", ".ts":"TypeScript", ".tsx":"TypeScript",
        ".php":"PHP", ".kt":"Kotlin", ".rs":"Rust", ".go":"Go", ".cs":"C#", ".java":"Java",
        ".c":"C", ".cpp":"C++", ".ps1":"PowerShell", ".html":"HTML", ".css":"CSS",
        ".rb":"Ruby", ".dart":"Dart", ".sh":"Shell", ".jsx":"JavaScript"}
RULES = {"agents.md","agents.override.md","claude.md","claude.local.md","gemini.md","skill.md"}
EXAMPLES = {"docs","archive","archives","examples","fixtures","samples","testdata","tests","test"}
# Words, styles, pictures and translations. Their names describe what people see, not what the program does.
INERT = {".md", ".rst", ".txt", ".css", ".svg", ".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".icns",
         ".strings", ".stringsdict", ".xcstrings", ".po", ".arb", ".xliff", ".xlf"}
MARKERS = {"package.swift", "build.gradle.kts", "build.gradle", "package.json", "pyproject.toml",
           "go.mod", "cargo.toml", "project.pbxproj", "composer.json", "pubspec.yaml", "requirements.txt"}


def discover(names):
    signals, rules, modules, languages = {}, [], set(), set()
    hints = set()
    def mark(key):
        signals.setdefault(key, name)
    for name in sorted(names, key=lambda s: (s.count("/"), s)):
        path = PurePosixPath(name.lower())
        parts, base, ext = path.parts, path.name, path.suffix
        if base in RULES and not set(parts[:-1]) & {"vendor","third_party","node_modules",".loom"}:
            rules.append(name)
        if set(parts[:-1]) & (EXAMPLES | {".loom","vendor","third_party","node_modules"}):
            continue
        if base in MARKERS:
            modules.add(str(PurePosixPath(name).parent))
        # Navigation hints only. Never infer permission or coverage from a name.
        stem = path.stem
        if ext not in INERT and stem in {"desktop", "tkinter", "desktop_theme", "desktop_controls"}:
            hints.add("desktop")
        if ext not in INERT and (stem in {"playwright", "selenium", "browser", "webdriver", "playwright.config"}
                                 or stem.startswith("browser_")):
            hints.add("browser")
        if ("sqlite" in stem and ext not in INERT) or ext in {".sqlite", ".sqlite3"}:
            hints.add("sqlite")
        if ext not in INERT and ("telegram" in stem or "telegram" in parts):
            hints.add("telegram")
        if base in {"robots.txt", "sitemap.xml", "llms.txt"}:
            hints.add("public-web")
        if ext in LANG:
            languages.add(LANG[ext])
        if ext == ".py":
            mark("python")
        if ext == ".php":
            mark("php")
        if ext in {".htm",".html",".jsx",".tsx",".vue",".svelte",".css"}:
            mark("web")
        if base == "package.json":
            mark("node")
        if ext in {".mp3",".webp",".mp4",".wav"}:
            mark("media")
        if ("macos" in parts or base in {"settingswindow.swift","aboutwindowcontroller.swift"}
                or base.endswith("preferenceswindow.xib")):
            mark("macos")
        if "ios" in parts and ext in {".swift",".m",".plist"}:
            mark("ios")
        if base == "package.swift":
            mark("swiftpm")
        if base == "project.pbxproj":
            mark("xcode")
        if base in {"watchface.xml","watch_face.xml"} and "res" in parts:
            mark("wff")
            mark("android")
        if base == "androidmanifest.xml":
            mark("android")
        if "companion" in parts and base.startswith("build.gradle"):
            mark("mobile")
        if (base in {"localization.md","glossary.md","glossary.json","localization.json"}
                or ext in {".strings",".stringsdict",".xcstrings",".po",".xliff",".xlf",".arb",".resx",".resw"}
                or (base=="strings.xml" and any(p.startswith("values-") for p in parts))
                or (ext==".json" and set(parts[:-1]) & {"i18n","locales"})):
            mark("localization")
        if ext == ".ps1":
            mark("windows")
        if ext == ".sql" or "migrations" in parts:
            mark("persistence")
        if "migrations" in parts:
            mark("migration")
        if base in {"autostart.py","collect.py","scheduler.py","cron","worker.py"}:
            mark("automation")
        if base in {"feeds.json","etl.py"} or ext == ".csv":
            mark("data")
        if base in {"openapi.json","openapi.yaml","asgi.py","wsgi.py"}:
            mark("backend")
        if parts[-2:] == ("tools","acceptance.py"):
            mark("native")
    if not signals:
        if languages or not any(PurePosixPath(n).name.lower() not in RULES for n in names):
            signals["custom"] = "manual"
        else:
            signals["docs" if all(PurePosixPath(n).suffix.lower() in (".md",".txt",".rst") for n in names)
                    else "custom"] = "manual"
    return dict(signals=signals, modules=sorted(modules), rules=sorted(rules),
                languages=sorted(languages), hints=sorted(hints))


def obligations(profiles, floor):
    level = max([floor] + [CATALOG[key][0] for key in profiles], key=LEVELS.index)
    required = set(profiles) | {"regression"}
    if LEVELS.index(level) >= 2:
        required.update(["boundaries","recovery","mutation"])
    if LEVELS.index(level) >= 3:
        required.update(["faults","isolation"])
    if level == "release":
        required.add("package")
    return level, sorted(required)
