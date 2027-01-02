"""Portable, read-only component analysis. No imports from the inspected project."""
import ast
from collections import defaultdict, deque
import hashlib
import json
from pathlib import PurePosixPath as Path
import posixpath
import re

LIMIT = 2 * 1024 * 1024
LANGUAGES = {".py": "Python", ".js": "JavaScript", ".jsx": "JavaScript",
             ".cjs": "JavaScript", ".mjs": "JavaScript", ".ts": "TypeScript",
             ".tsx": "TypeScript", ".php": "PHP", ".css": "CSS", ".html": "HTML",
             ".tpl": "template", ".vue": "Vue", ".rs": "Rust", ".go": "Go",
             ".swift": "Swift", ".java": "Java", ".kt": "Kotlin", ".cs": "C#",
             ".sh": "Shell", ".ps1": "PowerShell", ".c": "C", ".h": "C", ".cpp": "C++"}
MANIFESTS = {"pyproject.toml", "package.json", "Cargo.toml", "go.mod", "Package.swift",
             "composer.json", "build.gradle", "build.gradle.kts", "requirements.txt"}
JS = (".js", ".cjs", ".mjs", ".ts", ".tsx", ".jsx", ".vue")
WEB = JS + (".css", ".html", ".tpl", ".php")
STATIC = re.compile(
    r"""(?:\b(?:import|export)\s*(?:[^;'"`]*?\bfrom\s*)?|\b(?:require|import)\s*\(\s*"""
    r"""|\b(?:src|href)\s*=\s*|@import\s+|url\(\s*|new\s+URL\(\s*)['"]([^'"\n]+)['"]""")
INCLUDE = re.compile(r"""\b(?:require|include)(?:_once)?\s*\(?\s*(__DIR__\s*\.\s*)?['"]([^'"]+)['"]""")
DYNAMIC = re.compile(r"""\b(?:require|import)\s*\(\s*(?!\s*['"])|(?:require|import)\s*\(\s*['"][^'"]+['"]\s*\+""")
REF = re.compile(r"""['"]([./\w@+-]+\.[A-Za-z0-9]{1,10})['"]""")
TEST = re.compile(r"(^|/)(?:test[^/]*\.py|[^/]+_test\.py|[^/]+(?:\.test|\.spec)\.[mc]?[jt]sx?|[^/]+_test\.go|[^/]+Test\.php)$")


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def py_imports(node, path):
    """Yield local module candidates, retaining package initializers."""
    parts = path.split("/")[:-1]
    if isinstance(node, ast.Import):
        for item in node.names:
            yield item.name.replace(".", "/"), False, False
        return
    if node.level:
        parts = parts[:len(parts) + 1 - node.level]
    else:
        parts = []
    if node.module:
        parts.extend(node.module.split("."))
    if parts:
        yield "/".join(parts), bool(node.level), False
    for item in node.names:
        yield "/".join(parts + [item.name]), bool(node.level), True


def walk(edges, seeds):
    """Shortest evidence paths from each changed input to its consumers, including cycles."""
    readers = defaultdict(set)
    for owner, inputs in edges.items():
        for item in inputs:
            readers[item].add(owner)
    routes = {name: [name] for name in sorted(set(seeds))}
    todo = deque(routes)
    while todo:
        item = todo.popleft()
        for consumer in sorted(readers[item]):
            if consumer not in routes:
                routes[consumer] = routes[item] + [consumer]
                todo.append(consumer)
    return routes


def inputs(edges, sinks):
    result = set(sinks)
    todo = list(result)
    while todo:
        for item in edges.get(todo.pop(), ()):
            if item not in result:
                result.add(item)
                todo.append(item)
    return sorted(result)


def entry_calls(tree):
    """Calls guarded by the standard Python script entry condition, excluding its else arm."""
    guarded = set()
    for node in tree.body:
        if not isinstance(node, ast.If) or not isinstance(node.test, ast.Compare):
            continue
        test = node.test
        if len(test.ops) != 1 or not isinstance(test.ops[0], ast.Eq):
            continue
        left, right = test.left, test.comparators[0]
        if isinstance(right, ast.Name):
            left, right = right, left
        if (isinstance(left, ast.Name) and left.id == "__name__"
                and isinstance(right, ast.Constant) and right.value == "__main__"):
            for statement in node.body:
                guarded.update(child for child in ast.walk(statement) if isinstance(child, ast.Call))
    return guarded


def analyze(names, load):
    """Read only inventoried source paths. Never open a path found in source text."""
    names = set(names)
    edges, issues, wrappers, components = {}, {}, {}, {}
    entry_inputs = defaultdict(set)
    launches = defaultdict(set)
    manifests = {posixpath.dirname(p) for p in names if Path(p).name in MANIFESTS}
    folders = {posixpath.dirname(p) for p in names}
    packages = defaultdict(list)
    entries = {}
    for path in sorted(names):
        if Path(path).name != "package.json":
            continue
        try:
            body = load(path)
            doc = json.loads(body) if len(body) <= LIMIT else None
            if not isinstance(doc, dict):
                issues[path] = ["invalid manifest"]
                continue
            scripts = doc.get("scripts", {})
            if not isinstance(scripts, dict) or any(k in scripts for k in ("pretest", "posttest")) or (
                    "test" in scripts and scripts["test"] != "node --test"):
                wrappers[path] = ["package test lifecycle"]
                issues[path] = ["inspect nested command"]
            if isinstance(doc.get("name"), str) and doc["name"]:
                base = posixpath.dirname(path)
                packages[doc["name"]].append(base)
                entries[base] = doc
        except (ValueError, RecursionError):
            issues[path] = ["unreadable manifest"]

    def scan(path, lang):
        folder = posixpath.dirname(path)
        found, gaps, commands = {}, set(), set()

        def add(candidate, kind):
            candidate = posixpath.normpath(candidate)
            if candidate not in names:
                return False
            if candidate != path:
                if kind == "entry":
                    entry_inputs[path].add(candidate)
                else:
                    found.setdefault(candidate, kind)
                    if kind == "command":
                        launches[path].add(candidate)
            return True

        def asset(item, kind="resource"):
            if isinstance(item, str) and len(item) < 512 and not item.startswith(("/", "\\")):
                for base in (folder, ""):
                    add(posixpath.join(base, item.replace("\\", "/")), kind)

        def javascript(item):
            if item.startswith("#") and Path(path).suffix in JS:
                gaps.add("package import alias")
                return
            item = re.split(r"[?#]", item)[0]
            if not item or "://" in item or item.startswith(("data:", "node:")):
                return
            package = next((k for k in packages if item == k or item.startswith(k + "/")), None)
            if package:
                if len(packages[package]) != 1:
                    gaps.add("ambiguous workspace package")
                    return
                base = packages[package][0]
                add(posixpath.join(base, "package.json"), "workspace")
                suffix = item[len(package):].lstrip("/")
                doc = entries[base]
                exports = doc.get("exports")
                if isinstance(exports, dict):
                    exports = exports.get("./" + suffix if suffix else ".", exports)
                if exports is not None and not isinstance(exports, str):
                    gaps.add("conditional package exports")
                if isinstance(exports, str) and (not suffix or isinstance(doc["exports"], dict)):
                    suffix = exports
                if not suffix:
                    if doc.get("module") and doc.get("module") != doc.get("main"):
                        gaps.add("package loader choice")
                    for field in ("main", "module"):
                        if isinstance(doc.get(field), str):
                            suffix = doc[field]
                            break
                item = posixpath.join(base, suffix or "index")
            elif item.startswith("/"):
                item = item[1:]
            elif item.startswith(".") or Path(item).suffix:
                item = posixpath.join(folder, item)
            else:
                if item.startswith(("@/", "~/")):
                    gaps.add("unresolved alias")
                return
            matched = False
            for suffix in ("",) + JS + tuple("/index" + s for s in JS):
                matched |= add(item.rstrip("/") + suffix, "import")
            if not matched and package:
                # An exports map can be conditional. Do not guess its entry point.
                gaps.add("package entry requires review")
            elif not matched and item.endswith(JS + (".css", ".json")):
                gaps.add("missing local resource")
            elif not matched and not Path(item).suffix:
                gaps.add("unresolved local import")

        raw = load(path)
        if len(raw) > LIMIT:
            issues[path] = ["large source"]
            return
        try:
            source = raw.decode("utf-8-sig")
            if lang == "Python":
                tree = ast.parse(source)
                guarded = entry_calls(tree)
                runners = {"Popen", "check_call", "check_output", "system", "discover"}
                modules = {"subprocess"}
                for node in ast.walk(tree):
                    if isinstance(node, ast.Import):
                        modules.update(a.asname or a.name for a in node.names if a.name == "subprocess")
                    elif isinstance(node, ast.ImportFrom) and node.module == "subprocess":
                        runners.update(a.asname or a.name for a in node.names)
                for node in ast.walk(tree):
                    if isinstance(node, (ast.Import, ast.ImportFrom)):
                        for parent in Path(path).parents:
                            add(str(parent / "__init__.py"), "package")
                        for target, relative, optional in py_imports(node, path):
                            match = False
                            for prefix in (("",) if relative else ("", folder, "src")):
                                key = posixpath.join(prefix, target)
                                match |= add(key + ".py", "import")
                                match |= add(key + "/__init__.py", "package")
                                parent = posixpath.dirname(key)
                                while parent:
                                    add(parent + "/__init__.py", "package")
                                    parent = posixpath.dirname(parent)
                            if relative and not match and not optional and target not in folders:
                                gaps.add("unresolved relative import")
                    elif isinstance(node, ast.Call):
                        name = getattr(node.func, "attr", getattr(node.func, "id", ""))
                        if name in ("__import__", "import_module", "exec", "eval", "glob", "rglob",
                                    "listdir", "iterdir", "walk", "run_module", "load_tests"):
                            gaps.add("dynamic input")
                        if name in ("open", "read_text", "read_bytes", "run_path", "Path", "with_name",
                                    "get_template", "render_template", "read_csv"):
                            expression = node.args[0] if node.args and name not in ("read_text","read_bytes") else node.func
                            if isinstance(expression, ast.Constant) and isinstance(expression.value, str):
                                kind = "entry" if node in guarded else "resource"
                                if name == "run_path":
                                    run_as = next((k.value for k in node.keywords if k.arg == "run_name"),
                                                  node.args[2] if len(node.args) > 2 else ast.Constant(None))
                                    if not isinstance(run_as, ast.Constant) or any(k.arg is None for k in node.keywords):
                                        gaps.add("dynamic script name")
                                        kind = "command"
                                    elif run_as.value == "__main__":
                                        kind = "command"
                                asset(expression.value, kind)
                            elif name not in ("Path", "with_name"):
                                gaps.add("computed file name")
                        if name in runners or (isinstance(node.func, ast.Attribute)
                                and getattr(node.func.value, "id", "") in modules):
                            commands.add(name)
                            for arg in node.args[:1]:
                                for value in ast.walk(arg):
                                    if isinstance(value, ast.Constant) and isinstance(value.value, str):
                                        asset(value.value, "command")
                            gaps.add("inspect nested command")
            elif Path(path).suffix in WEB:
                for item in STATIC.findall(source):
                    javascript(item)
                if Path(path).suffix in JS:
                    for token in re.finditer(r"\b(?:import\b(?!\s*[.(])|export\s*(?:\*|\{[^}]*\})\s*from\b)", source):
                        if not STATIC.match(source, token.start()):
                            gaps.add("unresolved import statement")
                for call in re.finditer(r"\b(readFileSync|readFile|fetch|file_get_contents)\s*\(([^)\n]*)", source):
                    literal = REF.match(call[2].lstrip())
                    if literal:
                        asset(literal[1])
                    else:
                        gaps.add("computed file name")
                if Path(path).suffix == ".php":
                    for anchored, item in INCLUDE.findall(source):
                        if anchored:
                            item = item.lstrip("/")
                        asset(item, "include")
                        if posixpath.normpath(posixpath.join(folder, item)) not in names and item not in names:
                            gaps.add("unresolved include")
                    if re.search(r"\b(?:require|include)(?:_once)?\s*\(?\s*\$", source):
                        gaps.add("dynamic include")
                if DYNAMIC.search(source):
                    gaps.add("dynamic import")
                if (re.search(r"\b(?:exec|execSync|spawn|spawnSync|execFile|execFileSync|fork|shell_exec|proc_open)\s*\(", source)
                        or re.search(r"""['"](?:node:)?child_process['"]""", source)):
                    for item in REF.findall(source):
                        asset(item, "command")
                    commands.add("child process")
                    gaps.add("inspect nested command")
            elif Path(path).suffix in (".c", ".cpp", ".h"):
                for item in re.findall(r'(?m)^\s*#include\s*"([^"]+)"', source):
                    asset(item, "include")
            else:
                gaps.add("unresolved language conventions")
        except (SyntaxError, UnicodeError, ValueError, RecursionError):
            gaps.add("unreadable source")
        if found:
            edges[path] = dict(sorted(found.items()))
        if gaps:
            issues[path] = sorted(gaps)
        if commands:
            wrappers[path] = sorted(commands)

    tests, mutations = [], []
    for path in sorted(names):
        suffix = Path(path).suffix
        lang = LANGUAGES.get(suffix)
        if (TEST.search(path) or (path.startswith("tests/") and suffix == ".php")
                or ("test" in Path(path).parts[:-1] and suffix in JS)
                or re.search(r"(^|/)(test|test-[^/]+|[^/]+[-_]test)\.[mc]?js$", path)):
            tests.append(path)
        if lang and re.search(r"(^|[._/-])mutat(?:e|ions?|ors?)([._/-]|$)", path, re.I):
            mutations.append(path)
        if not lang:
            continue
        folder = posixpath.dirname(path)
        root = folder
        while root and root not in manifests:
            root = posixpath.dirname(root)
        if not root:
            root = path.split("/", 1)[0]
        unit = components.setdefault(root, dict(files=[], technologies=set()))
        unit["files"].append(path)
        unit["technologies"].add(lang)
        scan(path, lang)
    # Importing a library does not execute its script entry point. A launcher does.
    for owner, programs in launches.items():
        for program in sorted(programs):
            for item in sorted(entry_inputs.get(program, ())):
                edges[owner].setdefault(item, "command input")
    for owner, component in components.items():
        component["technologies"] = sorted(component["technologies"])
    owners = {n: k for k, group in components.items() for n in group["files"]}
    for owner, component in components.items():
        component["depends"] = sorted({owners[p] for n in component["files"] for p in edges.get(n, ())
                                        if p in owners and owners[p] != owner})
    data = dict(schema=1, components=components, edges=edges, tests=tests, issues=issues,
                wrappers=wrappers, manifests=sorted(manifests), mutation_tools=mutations,
                entry_inputs={name: sorted(values) for name, values in entry_inputs.items()})
    return dict(data, fingerprint=digest(data))



def observed(edges, changed, sources):
    """Follow production consumers only. A test importing two peers cannot join them."""
    allowed = set(sources)
    # New intermediate modules may precede registration. Never use a test as a bridge.
    readers = {n: deps for n, deps in edges.items()
               if n in allowed or not (TEST.search(n) or {"test", "tests"} & set(Path(n).parts))}
    paths = walk(readers, changed)
    return {n: chain for n, chain in paths.items() if n in allowed or n in changed}
