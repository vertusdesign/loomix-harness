"""Portable, read-only component analysis. No imports from the inspected project."""
import ast
from collections import defaultdict, deque
import hashlib
import json
from pathlib import PurePosixPath as Path
import posixpath
import re
import unicodedata
import warnings

LIMIT = 2 * 1024 * 1024
LANGUAGES = {".py": "Python", ".js": "JavaScript", ".jsx": "JavaScript",
             ".cjs": "JavaScript", ".mjs": "JavaScript", ".ts": "TypeScript",
             ".tsx": "TypeScript", ".mts": "TypeScript", ".cts": "TypeScript", ".php": "PHP", ".css": "CSS",
             ".html": "HTML", ".tpl": "template", ".jinja": "template", ".jinja2": "template", ".j2": "template",
             ".vue": "Vue", ".rs": "Rust", ".go": "Go",
             ".swift": "Swift", ".java": "Java", ".kt": "Kotlin", ".cs": "C#",
             ".sh": "Shell", ".ps1": "PowerShell", ".c": "C", ".h": "C", ".cpp": "C++"}
MANIFESTS = {"pyproject.toml", "package.json", "Cargo.toml", "go.mod", "Package.swift",
             "composer.json", "build.gradle", "build.gradle.kts", "requirements.txt"}
JS = (".js", ".cjs", ".mjs", ".ts", ".tsx", ".jsx", ".vue", ".mts", ".cts")
WEB = JS + (".css", ".html", ".tpl", ".php", ".jinja", ".jinja2", ".j2")
# The names between import and from end at the next such word. Otherwise each of them would read the rest of the file.
STATIC = re.compile(
    r"""(?:\b(?:import|export)\s*(?:(?:(?!\b(?:import|export)\b)[^;'"`]){0,4000}?\bfrom\s*)?|\b(?:require|import)\s*\(\s*"""
    r"""|\b(?:src|href)\s*=\s*|@import\s+|url\(\s*|new\s+URL\(\s*)['"]([^'"\n]+)['"]""")
INCLUDE = re.compile(r"""\b(?:require|include)(?:_once)?\s*\(?\s*(__DIR__\s*\.\s*)?['"]([^'"]+)['"]""")
DYNAMIC = re.compile(r"""\b(?:require|import)\s*\(\s*(?!\s*['"])|(?:require|import)\s*\(\s*['"][^'"]+['"]\s*\+""")
REF = re.compile(r"""['"]([./\w@+-]+\.[A-Za-z0-9]{1,10})['"]""")
# A product file such as testimonials.py only starts like a test. Outside a tests folder its content decides.
TEST = re.compile(r"(^|/)(?:(?:test_[^/]*|tests?|[^/]+_test)\.py|tests?/(?:[^/]+/)*test[^/]*\.py"
                  r"|[^/]+(?:\.test|\.spec)\.[mc]?[jt]sx?|[^/]+_test\.go|[^/]+Test\.php)$")
LOOSE = re.compile(r"(^|/)test[^/]*\.py$")
MUTATION = re.compile(r"(^|[._/-])mutat(?:e|ions?|ors?)([._/-]|$)", re.I)
# store/mutations.js and graphql/mutations.py are product code. A mutation tool lives with the tooling.
TOOLING = re.compile(r"^[^/]+$|(^|[._/-])(?:tests?|tools?|scripts?|ci|qa|bin|run(?:ner)?)([._/-]|$)", re.I)
RELATIVE = re.compile(r"""['"`](\.{1,2}/[\w@+./-]+)['"`]""")
LAUNCH = re.compile(r"popen|create_subprocess_\w+|startfile|(?:spawn|exec)[lv]p?e?|posix_spawnp?")
# One plain word such as data is a folder only where the code deals with paths.
PATHLIKE = re.compile(r"(?i)path|dir|folder|root|base|load|read|open|copy|tree|walk|scan|template|static|serve"
                      r"|source|resource|join|cwd|locat|files|connect|data|archive|translation|resolve_name|environ")
SETTINGS = (".json", ".ini", ".cfg", ".toml", ".yaml", ".yml")
WIDE = 200
# More files of one name than this are no answer.
SAME = 50
# These only shape a path and read nothing.
SHAPES = {"Path", "PurePath", "str", "fspath", "resolve", "absolute", "joinpath", "as_posix", "join", "dirname",
          "abspath", "realpath", "normpath"}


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
    """Calls and texts guarded by the standard Python script entry condition, excluding its else arm."""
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
                guarded.update(child for child in ast.walk(statement) if isinstance(child, (ast.Call, ast.Constant)))
    return guarded


def parse(source):
    """Syntax of a project file. Its own warnings are no concern of this inspection."""
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            return ast.parse(source)
        except MemoryError:
            raise ValueError("nested too deeply") from None


def located(tree):
    """Does the file build paths from __file__ for anything else than the import path?"""
    def imports(node):
        return isinstance(node, ast.Attribute) and node.attr == "path" and getattr(node.value, "id", "") == "sys"

    nodes, free, known = list(ast.walk(tree)), set(), {"__file__"}
    for node in nodes:
        owner = (node.func.value if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) else
                 node.targets[0] if isinstance(node, ast.Assign) else getattr(node, "target", None))
        if (imports(owner) or isinstance(owner, ast.Subscript) and imports(owner.value)
                or isinstance(node, ast.Compare) and any(map(imports, node.comparators))):
            free.update(ast.walk(node))
    # A name that only carries the folder onward is no read of its own.
    assigned = [node for node in nodes if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name)
                and all(getattr(call.func, "attr", getattr(call.func, "id", "")) in SHAPES
                        for call in ast.walk(node.value) if isinstance(call, ast.Call))]
    while True:
        carried = [node for node in assigned if node not in free and any(
            isinstance(item, ast.Name) and item.id in known for item in ast.walk(node.value))]
        if not carried:
            break
        for node in carried:
            known.update(target.id for target in node.targets if isinstance(target, ast.Name))
            free.update(ast.walk(node))
    return any(node not in free and (isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load) and node.id in known
                                     or isinstance(node, ast.Attribute) and node.attr == "__file__") for node in nodes)


def plain(name):
    """macOS and Windows find Data.ini as data.ini, and a name can hold an accent in two forms."""
    return unicodedata.normalize("NFC", name).casefold()


def texts(nodes):
    """Yield each text with its place: part of a longer name, or used where the code deals with paths."""
    silent, part, wide, lists, firsts = set(), set(), set(), set(), {}

    def mark(value, group):
        for item in value.elts if isinstance(value, (ast.List, ast.Tuple, ast.Set)) else [value]:
            group.add(id(item))

    def below(item):
        """data/ at the start already says where the file lies. ../ and %s/ do not."""
        text = re.split(r"[%{*?\[]", item.value)[0] if isinstance(getattr(item, "value", None), str) else ""
        return bool(text.rpartition("/")[0].strip("./"))

    def ending(item):
        return isinstance(item, ast.Constant) and isinstance(item.value, str) and item.value.startswith(".")

    for node in nodes:
        if isinstance(node, ast.Expr):
            silent.add(id(node.value))  # A docstring reads nothing.
        elif isinstance(node, ast.JoinedStr):
            part.update(map(id, node.values))
            if below(node.values[0] if node.values else None):
                silent.update(id(item) for item in node.values[1:] if ending(item))
        elif isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Mod, ast.Div)):
            first, chain = firsts.get(id(node), node.left), []
            while isinstance(first, ast.BinOp) and isinstance(first.op, ast.Add):
                chain.append(id(first))  # Parents come first, so each long sum is followed only once.
                first = first.left
            firsts.update(dict.fromkeys(chain, first))
            if isinstance(node.op, ast.Add) and below(first) and ending(node.right):
                silent.add(id(node.right))
            for value in (node.left, node.right):
                mark(value, wide if isinstance(node.op, ast.Div) else part)
        elif isinstance(node, ast.Call):
            name = getattr(node.func, "attr", getattr(node.func, "id", ""))
            if name in ("format", "split"):
                (part if name == "format" else lists).add(id(getattr(node.func, "value", None)))
            elif name == "with_suffix" and node.args:
                mark(node.args[0], part)
            if getattr(getattr(node.func, "value", None), "attr", "") == "environ":
                name = "environ"  # os.environ.setdefault("SETTINGS", "app.settings")
            for key, value in [*((name, v) for v in node.args), *((name + " " + str(k.arg), k.value) for k in node.keywords)]:
                if PATHLIKE.search(key):
                    mark(value, wide)
        elif isinstance(node, (ast.Assign, ast.AnnAssign)):
            for target in node.targets if isinstance(node, ast.Assign) else [node.target]:
                target = target.value if isinstance(target, ast.Subscript) else target
                if PATHLIKE.search(getattr(target, "attr", getattr(target, "id", ""))) and node.value:
                    mark(node.value, wide)
        elif isinstance(node, ast.arguments):
            named = [*getattr(node, "posonlyargs", []), *node.args]
            for arg, value in [*zip(named[len(named) - len(node.defaults):], node.defaults),
                               *zip(node.kwonlyargs, node.kw_defaults)]:
                if value and PATHLIKE.search(arg.arg):
                    mark(value, wide)
    for node in nodes:
        if isinstance(node, ast.Constant) and isinstance(node.value, (str, bytes)) and id(node) not in silent:
            content = node.value if isinstance(node.value, str) else node.value.decode("utf-8", "ignore")
            for text in content.split() if id(node) in lists else [content]:
                yield node, text, id(node) in part, id(node) in wide


def analyze(names, load):
    """Read only inventoried source paths. Never open a path found in source text."""
    names = set(names)
    modules_by_name = defaultdict(list)
    for path in sorted(names):
        if path.endswith(".py"):
            base = path[:-len("/__init__.py")] if path.endswith("/__init__.py") else path[:-3]
            modules_by_name[posixpath.basename(base)].append((base, path))
    edges, issues, wrappers, components = {}, {}, {}, {}
    entry_inputs = defaultdict(set)
    launches = defaultdict(set)
    manifests = {posixpath.dirname(p) for p in names if Path(p).name in MANIFESTS}
    files, below = defaultdict(list), defaultdict(list)
    for path in sorted(names):
        files[plain(posixpath.basename(path))].append(path)
        for parent in Path(path).parents:
            below["" if str(parent) == "." else str(parent)].append(path)
    folders, folders_by_name = {"", *below}, defaultdict(list)
    for path in sorted(below):
        folders_by_name[plain(posixpath.basename(path))].append(path)
    suffixes = {plain(Path(path).suffix) for path in names} - {""}
    crowded, moved = {}, set()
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
                    "test" in scripts and scripts["test"] != "node --test"
                    and "no test specified" not in str(scripts["test"])):  # The placeholder of npm init runs nothing.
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
        script = lang == "JavaScript" or Path(path).suffix in JS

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

        def package(base):
            while base.strip("/"):
                add(base + "/__init__.py", "package")
                base = posixpath.dirname(base)

        def module(target, relative=False):
            """Edges to one module in the places where Python looks without further settings."""
            match = False
            for prefix in (("",) if relative else ("", folder, "src")):
                key = posixpath.join(prefix, target)
                match |= add(key + ".py", "import")
                match |= add(key + "/__init__.py", "package")
                package(posixpath.dirname(key))
            return match

        def elsewhere(target):
            """sys.path or the test runner can lead to any folder. Take every file the name could mean."""
            found = [(base, item) for base, item in modules_by_name.get(posixpath.basename(target), ())
                     if base.endswith("/" + target)]
            if len(found) > SAME:
                gaps.add("common module name")
                return True
            for base, item in found:
                add(item, "import")
                package(posixpath.dirname(base))
            return bool(found)

        def literal(text, part=False, wide=False, kind="resource", python=False):
            """A text can name a file, a folder or a module. Take every place in the project that it could mean."""
            text = text.replace("\\", "/")
            pieces = [p for p in text.split("/") if p not in ("", ".", "..")]
            if not pieces or len(text) > 512 or "\n" in text or "://" in text:
                return
            name, end = plain("/".join(pieces)), plain(pieces[-1])
            fixed = re.split(r"[%{*?\[]", text)[0]
            part |= fixed != text
            matches = []
            if end in files and ("." in end or "/" in text or wide):
                matches = [p for p in files[end] if plain("/" + p).endswith("/" + name)]
                if not matches and (part or text.startswith(("/", ".."))):
                    matches = files[end]
                if not python:  # A page or script names its files from its own folder or from the root.
                    near = {posixpath.normpath(posixpath.join(base, text.lstrip("/"))) for base in (folder, "")}
                    matches = [p for p in matches if p in near] or matches
            if len(matches) > SAME:
                gaps.add("common file name")
                return
            for item in matches:
                add(item, kind)
            if part and not matches and not fixed.rpartition("/")[0].strip("./") and Path("x" + end).suffix in suffixes:
                gaps.add("computed file name")  # Only the ending is known, as in name + ".ini".
                return
            if python and wide and not matches and text.isidentifier():
                module(text)  # locate("settings") or an environment variable can name a module of its own.
            if python and not matches and re.fullmatch(r"[^\W\d]\w*(?:[.:][^\W\d]\w*)+", text):
                # A dotted text such as app.core.Short can be imported by mock.patch, logging or a framework.
                keys = re.split("[.:]", text)
                any([module("/".join(keys[:size])), elsewhere("/".join(keys[:size]))] != [False, False]
                    for size in range(len(keys), 0, -1))
            if matches or not (wide or "/" in text):
                return
            if part:  # The rest of the name follows at run time.
                name = plain("/".join(p for p in fixed.rpartition("/")[0].split("/") if p not in ("", ".", "..")))
            found = [p for p in folders_by_name.get(posixpath.basename(name), ()) if plain("/" + p).endswith("/" + name)]
            if name and found:
                if sum(len(below[p]) for p in found) > WIDE:
                    gaps.add("large folder as input")
                else:
                    for item in sorted({item for p in found for item in below[p]}):
                        add(item, kind)

        def javascript(item):
            if item.startswith("#") and script:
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
            for suffix in ("",) + JS + (".json",) + tuple("/index" + s for s in JS):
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
            if lang != "settings":  # A large table of data holds no names to follow.
                issues[path] = ["large source"]
            return
        try:
            source = raw.decode("utf-8-sig", "ignore" if lang == "settings" else "strict")
            if lang == "Python":
                tree = parse(source)
                everything = list(ast.walk(tree))
                nodes = [node for node in everything if isinstance(node, (ast.Import, ast.ImportFrom, ast.Call))]
                if "__file__" in source and located(tree):
                    gaps.add("computed file name")
                guarded = entry_calls(tree)
                if path.endswith("__init__.py"):
                    # A star import of this package loads the modules that __all__ names.
                    for node in tree.body:
                        if not isinstance(node, (ast.FunctionDef, ast.ClassDef)) and any(
                                getattr(item, "id", "") == "__all__" for item in ast.walk(node)):
                            for item in ast.walk(node):
                                if isinstance(item, ast.Constant) and isinstance(item.value, str) and item.value.isidentifier():
                                    module(posixpath.join(folder, item.value), True)
                runners = {"Popen", "check_call", "check_output", "system", "discover"}
                modules = {"subprocess"}
                loaders = {"__import__", "import_module", "exec", "eval", "glob", "rglob",
                           "listdir", "iterdir", "walk", "run_module", "load_tests", "iglob", "scandir", "fwalk",
                           "iter_modules", "walk_packages", "load_module"}
                if re.search(r"\bsys\s*\.\s*path\b|\bfrom\s+sys\s+import\b|\baddsitedir\b|\bPYTHONPATH\b", source):
                    moved.add(path)
                for node in nodes:
                    if isinstance(node, ast.Import):
                        modules.update(a.asname or a.name for a in node.names if a.name == "subprocess")
                    elif isinstance(node, ast.ImportFrom) and node.module == "subprocess":
                        runners.update(a.asname or a.name for a in node.names)
                    elif isinstance(node, ast.ImportFrom):
                        for group in (runners, loaders):
                            group.update(a.asname for a in node.names if a.asname and a.name in group)
                        runners.update(a.asname for a in node.names if a.asname and LAUNCH.fullmatch(a.name))
                for node in nodes:
                    if isinstance(node, (ast.Import, ast.ImportFrom)):
                        for parent in Path(path).parents:
                            add(str(parent / "__init__.py"), "package")
                        for target, relative, optional in py_imports(node, path):
                            match = module(target, relative)
                            if relative and not match and not optional and target not in folders:
                                gaps.add("unresolved relative import")
                            if not relative and match:
                                crowded.setdefault(path, set()).add(target)
                            elif not relative:
                                elsewhere(target)
                    elif isinstance(node, ast.Call):
                        name = getattr(node.func, "attr", getattr(node.func, "id", ""))
                        if name in loaders:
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
                        if name in runners or LAUNCH.fullmatch(name) or (isinstance(node.func, ast.Attribute)
                                and getattr(node.func.value, "id", "") in modules):
                            commands.add(name)
                            for arg in node.args[:1]:
                                for value in ast.walk(arg):
                                    if isinstance(value, ast.Constant) and isinstance(value.value, str):
                                        asset(value.value, "command")
                            gaps.add("inspect nested command")
                for node, text, part, wide in texts(everything):
                    literal(text, part, wide, "entry" if node in guarded else "resource", True)
            elif lang == "JavaScript" or Path(path).suffix in WEB:
                for item in STATIC.findall(source):
                    javascript(item)
                for item in REF.findall(source):
                    if not item.startswith("."):
                        literal(item)
                for item in re.findall(r"`([^`$\n]*/)[^`$\n/]*\$\{", source):
                    literal(item, True)
                for item in RELATIVE.findall(source):
                    target = posixpath.join(folder, item).rstrip("/")
                    for suffix in ("",) + JS + (".json",) + tuple("/index" + s for s in JS):
                        add(target + suffix, "import")
                if script:
                    for token in re.finditer(r"\b(?:import\b(?!\s*[.(])|export\s*(?:\*|\{[^}]*\})\s*from\b)", source):
                        if not STATIC.match(source, token.start()):
                            gaps.add("unresolved import statement")
                if script and re.search(r"\b__dirname\b|\bimport\.meta\.(?:url|dirname|filename)\b", source):
                    gaps.add("computed file name")
                for call in re.finditer(r"\b(readFileSync|readFile|readdirSync|readdir|createReadStream|cpSync|copyFileSync"
                                        r"|fetch|file_get_contents)\s*\(([^)\n]*)", source):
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
            elif lang == "settings":
                for item in set(re.findall(r"\b[^\W\d]\w*(?:\.[^\W\d]\w*)+", source)):
                    literal(item, python=True)  # A logging table in a file names classes too.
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

    def written(path):
        """Can product code such as testimonials.py hold a test after all?"""
        return re.search(rb"TestCase|unittest|\bdef\s+test|\bload_tests\b", load(path)[:LIMIT])

    tests, mutations = [], []
    for path in sorted(names):
        suffix = Path(path).suffix
        lang = LANGUAGES.get(suffix)
        if not suffix and not Path(path).name.startswith("."):
            first = re.match(rb"#!.*", load(path)[:200])  # A command without a suffix names its language there.
            lang = first and ("Python" if b"python" in first[0] else "JavaScript" if b"node" in first[0] else "Shell")
        if (TEST.search(path) or LOOSE.search(path) and written(path) or (path.startswith("tests/") and suffix == ".php")
                or ("test" in Path(path).parts[:-1] and suffix in JS)
                or re.search(r"(^|/)(test|test-[^/]+|[^/]+[-_]test)\.[mc]?js$", path)):
            tests.append(path)
        if lang and MUTATION.search(path) and TOOLING.search(path) and path not in tests:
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
    done, todo = set(names) - {p for p in names if p.endswith(SETTINGS)}, True
    while todo:
        todo = sorted({item for found in edges.values() for item in found} - done - issues.keys())
        done.update(todo)
        for path in todo:
            if Path(path).name not in MANIFESTS:
                scan(path, "settings")
    # A changed sys.path can prefer another file of the same name, also for the modules that import it.
    for path in sorted(crowded.keys() & walk(edges, moved).keys()):
        for target in sorted(crowded[path]):
            others = [item for base, item in modules_by_name.get(posixpath.basename(target), ())
                      if base.endswith("/" + target) and item != path]
            if len(others) > SAME:
                issues[path] = sorted({*issues.get(path, ()), "common module name"})
            else:
                for item in others:
                    edges.setdefault(path, {}).setdefault(item, "import")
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
