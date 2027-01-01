"""Could an edit of a test file switch off or change a test that was already there?

An old test stays exactly as it is. The file may gain whole new tests, helpers, imports and constants under new
names, and rows of a table if the test runner counts each row as a case of its own. Statements in an old test are
no exception, not even at its end. Deferred checks, counted assertions and tear-down code can depend on them.
An old helper stays as it is too, because the old tests use it. A new test gets a subclass or a helper of its own.
Nothing new may run while the file loads, because that is before the old tests. So a constant or a row holds plain
values and new objects, and only an import can run code of another file.
Python is compared as a syntax tree, other languages as text. Nothing runs here. This is a set of allowed forms and no
proof, so some things stay for the separate reviewer. A new test can change shared state, as it could from a new file.
It can replace a test that its class inherits from another file. A new fixture can replace one of conftest.py, and a
new Java or Kotlin class can hide one of the app in the same package.
"""

import ast
from collections import Counter
from pathlib import PurePosixPath
import posixpath
import re
import unittest
import warnings

SCRIPT = {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".mts", ".cts"}
TYPED = {".java", ".cs"}
# Only languages with tested examples. An edit of any other test file needs FULL, a new file does not.
READABLE = SCRIPT | TYPED | {".swift", ".kt", ".kts", ".go", ".rs", ".rb"}

CHANGED = "An old line changed, moved or is gone. Put new imports, rows and tests on lines of their own"
TABLE_ROW = ("Rows may only join a table whose rows are separate cases, such as parametrize or a last loop with subTest. "
             "Put this one into a whole new test")
HELPER = "An old helper stays as it is, because the old tests use it. Make a subclass or a new helper: "
REOPENS = "At this level it can change the app itself. Put it into the new test class: "
INSIDE = "An old test or helper stays as it is. Put new statements into a whole new test"


class _Refused(Exception):
    pass


def _need(condition, reason):
    if not condition:
        raise _Refused(reason)


# Python

BASES = {"TestCase", "IsolatedAsyncioTestCase"}
CASE = set(dir(unittest.IsolatedAsyncioTestCase))
HOOKS = re.compile(r"(?:set_?up|tear_?down)(?:_?(?:method|class|module|function|package|testdata))?|async(?:SetUp|TearDown)|"
                   r"(?:setUp|tearDown)(?:Class|Module|TestData|Package)|load_tests|test_suite|skip|todo|pytest\w*|__\w+", re.I)
# Calls that may build a constant, because they neither change what they get nor leave the file.
VALUES = {"len", "sorted", "list", "set", "dict", "tuple", "str", "repr", "int", "float", "bool", "bytes", "type", "isinstance",
          "sum", "min", "max", "abs", "round", "frozenset", "range", "namedtuple", "date", "datetime", "timedelta", "compile",
          "resolve", "absolute", "joinpath", "encode", "split", "join", "format", "param", "field", "dedent", "strip", "lstrip",
          "rstrip", "replace", "lower", "upper", "splitlines", "dumps", "loads", "getLogger", "dirname", "abspath", "getenv",
          "auto", "UUID", "b64encode", "decode"}
CHANGERS = {"clear", "pop", "popitem", "remove", "discard", "append", "extend", "insert", "add", "update", "setdefault", "sort",
            "reverse"}
# Marks of a helper. Any other one could run its own code when the file loads.
QUIET = {"fixture", "yield_fixture", "staticmethod", "classmethod", "property", "setter", "cached_property", "contextmanager",
         "asynccontextmanager", "dataclass", "lru_cache", "cache", "wraps", "overload", "abstractmethod", "override", "total_ordering",
         "define", "frozen", "unique", "final", "runtime_checkable"}
# These run as soon as somebody uses the class or its subclass.
EAGER = {"__init_subclass__", "__set_name__", "__class_getitem__", "__prepare__"}
# Fixtures of common plugins that others need without naming them in the test.
PLUGIN = re.compile(r"event_loop\w*|django_db_\w+|anyio_backend\w*|celery_\w+|live_server\w*")
OUTCOME = re.compile(r"skip\w*|xfail|expectedFailure")
FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)


def _bound(alias):
    return alias.asname or alias.name.partition(".")[0]


def _root(node):
    while isinstance(node, (ast.Attribute, ast.Subscript, ast.Call, ast.Starred)):
        node = node.func if isinstance(node, ast.Call) else node.value
    return node.id if isinstance(node, ast.Name) else None


def _called(node):
    return getattr(node.func, "attr", getattr(node.func, "id", None)) if isinstance(node, ast.Call) else None


def _name(node):
    """The last name of a mark or a call, for example "raises" in pytest.raises(ValueError)."""
    return _called(node) or getattr(node, "attr", getattr(node, "id", None))


def _plain(node):
    """Does this constructor only keep what it gets?"""
    return node.name == "__init__" and all(
        isinstance(n, (ast.Assign, ast.AnnAssign)) and isinstance(n.value, (ast.Name, ast.Constant)) and all(
            isinstance(target, ast.Attribute) and getattr(target.value, "id", None) == "self"
            for target in (n.targets if isinstance(n, ast.Assign) else [n.target]))
        or isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant) for n in node.body)


def _table(node):
    """The table behind "in CASES" or "in CASES.items()"."""
    return node.func.value if _called(node) == "items" and not node.args and isinstance(node.func, ast.Attribute) else node


def _separate(node):
    """Does this loop run every row as a case of its own?"""
    return (isinstance(node, ast.For) and not node.orelse and len(node.body) == 1 and isinstance(node.body[0], ast.With)
            and _called(node.body[0].items[0].context_expr) == "subTest")


class _Python:
    def __init__(self, prior, current):
        trees = []
        for text in (prior, current):
            try:
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore")
                    trees.append(ast.parse(text))
            except (SyntaxError, ValueError, RecursionError, MemoryError):
                raise _Refused("This Python cannot read the file. Put new tests into a new file") from None
        self.old, self.new = trees
        self.excused = re.search("xfail|expectedFailure", prior) is not None
        self.dumps, self.added, self.helpers = {}, [], []
        # Every way in which the old code can look a name up, and the names that belong to the whole file.
        self.used, self.attributes, self.defined, self.shared, self.values = set(), set(), set(), set(), set()
        for node in ast.walk(self.old):
            if isinstance(node, ast.Name):
                self.used.add(node.id)
            elif isinstance(node, ast.Attribute):
                self.attributes.add(node.attr)
            elif isinstance(node, ast.arg):
                self.used.add(node.arg)
            elif isinstance(node, ast.alias):
                self.used.add(_bound(node))
            elif isinstance(node, (*FUNCTIONS, ast.ClassDef)):
                self.defined.add(node.name)
            elif isinstance(node, ast.Constant) and isinstance(node.value, str) and re.fullmatch(r"[\w.]+", node.value):
                self.used.update(node.value.split("."))
        for node in self.old.body:
            names = [node.name] if isinstance(node, (*FUNCTIONS, ast.ClassDef)) else [
                _bound(n) if isinstance(n, ast.alias) else n.id for n in ast.walk(node)
                if isinstance(n, ast.alias) or isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)]
            self.shared.update(names)
            self.values.update(names if isinstance(node, (ast.Assign, ast.AnnAssign)) else ())
        # Module and class bodies run during import. Collect aliases in definition order,
        # without treating a local variable inside a function as shared input.
        self.shared_inputs = self.shared.copy()
        pending = [self.old]
        while pending:
            node = pending.pop()
            if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
                self.shared_inputs.add(node.id)
            if not isinstance(node, (*FUNCTIONS, ast.Lambda)):
                pending.extend(ast.iter_child_nodes(node))
        pending = list(reversed(self.new.body))
        while pending:
            node = pending.pop()
            if isinstance(node, ast.ClassDef):
                pending.extend(reversed(node.body))
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                self.shared_inputs.update(_bound(a) for a in node.names)
            if isinstance(node, (ast.Assign, ast.AnnAssign)) and node.value and self.reads_shared(node.value):
                self.shared_inputs.update(n.id for n in ast.walk(node) if isinstance(n, ast.Name)
                                          and isinstance(n.ctx, ast.Store))
        # The test cases of the standard library. Another package can use the same names and look for more in a class.
        self.modules = {_bound(a) for n in self.old.body if isinstance(n, ast.Import) for a in n.names if a.name == "unittest"}
        self.cases = {_bound(a) for n in self.old.body if isinstance(n, ast.ImportFrom) and n.module == "unittest" and not n.level
                      for a in n.names if a.name in BASES}
        # New code of this file that must not run while it loads: functions, and classes that call one of them when they
        # make an object.
        parts = [n for n in ast.walk(self.new) if isinstance(n, (*FUNCTIONS, ast.ClassDef)) and n.name not in self.defined]
        self.active = {n.name for n in parts if isinstance(n, FUNCTIONS) or any(
            isinstance(m, FUNCTIONS) and m.name.startswith("__") and not _plain(m) for m in n.body)}
        parts = [n for n in parts if isinstance(n, ast.ClassDef)]
        for _ in parts:
            more = {n.name for n in parts if n.name not in self.active and not all(self.inert(value, True) for value in [
                *n.bases, *n.keywords, *(m for m in n.body if not isinstance(m, (*FUNCTIONS, ast.ClassDef)))])}
            self.active |= more
            if not more:
                break
        self.classes = [n for n in ast.walk(self.old) if isinstance(n, ast.ClassDef)]
        # The same holds for old ones, unless the old file already does it.
        self.stops, loaded, waiting = set(), set(), [self.old]
        while waiting:
            node = waiting.pop()
            loaded.update({_called(node)} if isinstance(node, ast.Call) else ())
            waiting.extend(n for n in ast.iter_child_nodes(node) if not isinstance(n, (*FUNCTIONS, ast.Lambda)))
        for node in ast.walk(self.old):
            if isinstance(node, FUNCTIONS) and any(isinstance(n, ast.Raise) or isinstance(n, ast.Call) and OUTCOME.match(
                    _called(n) or "") for n in ast.walk(node)):
                self.stops.add(node.name)
        self.active |= {n.name for n in self.classes if n.name not in loaded and any(
            isinstance(m, FUNCTIONS) and m.name in ("__init__", "__new__", "__post_init__") and not _plain(m) for m in n.body)}
        self.groups, self.counts = {n.name for n in self.classes}, {}
        self.parents = {_root(base) for n in self.classes for base in n.bases}
        # Tables of loops that end a test and run every row in its own subTest.
        self.loops = {id(_table(n.body[-1].iter)) for n in ast.walk(self.old)
                      if isinstance(n, FUNCTIONS) and n.name.startswith("test") and _separate(n.body[-1]) and not self.excused}

    def dump(self, node):
        if id(node) not in self.dumps:
            self.dumps[id(node)] = ast.dump(node)
        return self.dumps[id(node)]

    def equal(self, left, right):
        if isinstance(left, list):
            return len(left) == len(right) and all(map(self.equal, left, right))
        return left is right or left is not None and right is not None and self.dump(left) == self.dump(right)

    # Old code

    def block(self, old, new, owner):
        count = 0
        for node in new:
            if count < len(old) and self.same(old[count], node):
                count += 1
            else:
                self.addition(node, owner)
        _need(count == len(old), CHANGED)

    def same(self, old, new):
        """Is this the old statement, perhaps with something allowed added inside?"""
        if self.equal(old, new):
            return True
        if type(old) is not type(new):
            return False
        if isinstance(old, ast.ImportFrom):
            was, now = ({(a.name, a.asname) for a in node.names} for node in (old, new))
            if (old.module, old.level) != (new.module, new.level) or not was < now:
                return False
            for alias in new.names:
                if (alias.name, alias.asname) not in was:
                    self.imported(alias)
            return True
        if isinstance(old, ast.ClassDef):
            if old.name != new.name:
                return False
            _need(self.equal(old.bases, new.bases) and self.equal(old.keywords, new.keywords)
                  and self.equal(old.decorator_list, new.decorator_list), CHANGED)
            self.block(old.body, new.body, new)
            return True
        if isinstance(old, FUNCTIONS):
            if old.name != new.name:
                return False
            _need(self.equal(old.args, new.args) and self.equal(old.returns, new.returns)
                  and len(old.decorator_list) == len(new.decorator_list)
                  and all(self.equal(a, b) or self.parameters(a, b)
                          for a, b in zip(old.decorator_list, new.decorator_list)), CHANGED)
            self.body(old, new)
            return True
        return self.table(old, new)

    def body(self, old, new):
        if self.equal(old.body, new.body):
            return
        _need(len(old.body) == len(new.body), (INSIDE if len(old.body) < len(new.body) else CHANGED) + ": " + old.name)
        for a, b in zip(old.body, new.body):
            _need(self.equal(a, b) or old.name.startswith("test") and self.table(a, b), CHANGED + ": " + old.name)

    # More cases

    def grown(self, old, new, last=False):
        """Do these two texts of a table differ only in more rows?"""
        if type(old) is not type(new):
            return False
        if isinstance(old, ast.Dict):
            if None in old.keys + new.keys:
                return False
            was, now = ([self.dump(k) + self.dump(v) for k, v in zip(d.keys, d.values)] for d in (old, new))
            rows = [v for k, v in zip(new.keys, new.values)]
            # 1 and True are the same key, so the later one would replace the old row.
            if not all(isinstance(k, ast.Constant) for k in new.keys) or len({k.value for k in new.keys}) != len(new.keys):
                return False
        elif isinstance(old, (ast.List, ast.Tuple, ast.Set)):
            was, now = ([self.dump(row) for row in table.elts] for table in (old, new))
            rows = new.elts
        else:
            return False
        count = 0
        for text, row in zip(now, rows):
            if count < len(was) and text == was[count]:
                count += 1
                continue
            # The whole table is built before the first case runs, so a call there could still skip the old ones.
            if last and count < len(was) or isinstance(row, ast.Starred) or not self.inert(row):
                return False
            self.clean(row)
        return count == len(was)

    def parameters(self, old, new):
        """@pytest.mark.parametrize with more cases."""
        if not (isinstance(old, ast.Call) and isinstance(new, ast.Call) and _called(old) == "parametrize"
                and self.equal(old.func, new.func) and len(old.args) == len(new.args) == 2 and self.equal(old.args[0], new.args[0])
                and [k.arg for k in old.keywords] == [k.arg for k in new.keywords]):
            return False
        prior, current = old.args[1], new.args[1]
        for a, b in zip(old.keywords, new.keywords):
            if a.arg == "ids" and isinstance(a.value, (ast.List, ast.Tuple)):
                # Keeping two independent subsequences can give an old case ID to a different input.
                if not (isinstance(prior, (ast.List, ast.Tuple)) and isinstance(current, type(prior))
                        and isinstance(b.value, type(a.value)) and len(prior.elts) == len(a.value.elts)
                        and len(current.elts) == len(b.value.elts) and self.grown(a.value, b.value, True)
                        and self.grown(prior, current, True)):
                    return False
            elif not self.equal(a, b):
                return False
        return self.grown(prior, current)

    def table(self, old, new):
        """More rows at the end of a loop over separate cases, or in a list that only such loops and parametrize use."""
        if isinstance(old, ast.For):
            was, now = _table(old.iter), _table(new.iter) if isinstance(new, ast.For) else None
            if not (now is not None and (was is old.iter) == (now is new.iter) and self.equal(old.target, new.target)
                    and self.equal(old.body, new.body) and self.equal(old.orelse, new.orelse) and self.grown(was, now)):
                return False
            _need(id(was) in self.loops and self.grown(was, now, True), TABLE_ROW)
            return True
        if not (isinstance(old, ast.Assign) and isinstance(new, ast.Assign) and self.equal(old.targets, new.targets)
                and len(old.targets) == 1 and isinstance(old.targets[0], ast.Name)):
            return False
        name = old.targets[0].id
        if self.equal(old.value, new.value) or not self.grown(old.value, new.value):
            return False
        lists = {id(n.args[1]) for n in ast.walk(self.old) if _called(n) == "parametrize" and len(n.args) > 1}
        loads = {id(n) for n in ast.walk(self.old) if name == getattr(n, "id", getattr(n, "attr", None)) and n is not old.targets[0]}
        _need(loads and loads <= lists | self.loops and (loads <= lists or self.grown(old.value, new.value, True)), TABLE_ROW)
        return True

    # New code

    def clean(self, node):
        """Nothing here may reach the old tests, the test runner or the whole process."""
        for part in ast.walk(node):
            _need(not isinstance(part, ast.Global), "An addition changes a value of the whole file")
            if isinstance(part, (ast.Attribute, ast.Subscript)) and isinstance(part.ctx, (ast.Store, ast.Del)):
                name = _root(part)
                _need(name not in self.shared and not any(
                    isinstance(n, ast.Attribute) and n.attr in ("__class__", "__dict__") for n in ast.walk(part)),
                      "An addition changes something that the old tests use: " + str(name))
                _need(name not in {"sys", "os", "builtins", "unittest", "pytest", "type", "vars"},
                      "An addition changes something of the whole process. Use a patch that ends with the test: " + str(name))
            if isinstance(part, ast.Attribute):
                _need(not (part.attr in {"_exit", "abort"} and _root(part) == "os" or part.attr == "exit" and _root(part) == "pytest"
                           or part.attr in ("__setattr__", "__delattr__")), "An addition can end the test run or replace old code: " + part.attr)
            if isinstance(part, ast.Call):
                name, root = _called(part), _root(part.func)
                target = _root(part.args[0]) if part.args else None
                replaces = name in ("setattr", "delattr") and (
                    target is None or target in self.shared | {"cls", "type", "sys", "os"})
                ends = name in ("kill", "killpg") and root == "os" and re.search(
                    "getp|value=0", self.dump(part.args[0] if part.args else part))
                _need(not (isinstance(part.func, ast.Name) and (name in {"_exit", "exec", "eval", "globals"} or replaces)
                           or ends or any(k.arg == "allow_module_level" for k in part.keywords)),
                      "An addition can end the test run or replace old code: " + str(name))
                _need(not (any(isinstance(a, ast.Name) and a.id in self.defined for a in part.args)
                           and (isinstance(part.func, ast.Call) or OUTCOME.fullmatch(name or ""))),
                      "An addition can switch off an old test: " + str(name))
                _need(not (isinstance(part.func, ast.Attribute) and name in CHANGERS and root in self.values),
                      "An addition changes something that the old tests use: " + str(root))

    def fresh(self, name, owner=None):
        _need(name not in self.used | self.defined and (owner is None or name not in self.attributes),
              "The old tests already use the name: " + name)
        _need(not HOOKS.fullmatch(name), "The test runner calls this by itself: " + name)

    def imported(self, alias, whole=False):
        name = _bound(alias)
        _need(alias.name != "*", "Import new names one by one instead of *")
        if whole and not alias.asname and name in self.shared and any(
                isinstance(n, ast.Import) and any(not a.asname and _bound(a) == name for a in n.names) for n in self.old.body):
            return  # "import os.path" next to "import os"
        self.fresh(name)

    def reads_shared(self, value):
        return any(isinstance(n, (ast.Name, ast.Attribute)) and isinstance(n.ctx, ast.Load)
                   and (n.id if isinstance(n, ast.Name) else n.attr) in self.shared_inputs
                   for n in ast.walk(value))

    def inert(self, value, runs=False):
        """Does the file run nothing but harmless code when it loads this value? A function in it may run too if "runs" is set."""
        if isinstance(value, ast.Lambda) and not runs:  # Its body runs later.
            return all(map(self.inert, [*value.args.defaults, *filter(None, value.args.kw_defaults)]))
        if runs and (getattr(value, "id", None) in self.active or getattr(value, "attr", None) in self.active):
            return False
        if isinstance(value, (ast.Await, ast.Yield, ast.YieldFrom, ast.NamedExpr)):
            return False
        # Building an example at import time can exhaust the iterator used by an old test.
        unpack = isinstance(value, ast.Assign) and any(isinstance(t, (ast.Tuple, ast.List)) for t in value.targets)
        membership = isinstance(value, ast.Compare) and any(isinstance(op, (ast.In, ast.NotIn)) for op in value.ops)
        if (unpack or membership or isinstance(value, (ast.comprehension, ast.Starred)) or _called(value) in {
                "sorted", "list", "set", "dict", "tuple", "bytes", "sum", "min", "max", "frozenset", "join"}):
            if self.reads_shared(value):
                return False
        if isinstance(value, ast.Call):
            name, of = _called(value) or "a", getattr(value.func, "value", None)
            known = (name in VALUES or name[0].isupper() or name == "get" and getattr(of, "attr", None) == "environ"
                     or isinstance(of, ast.Attribute) and of.attr == "mark"  # pytest.mark.skipif(...)
                     or isinstance(of, ast.Name) and of.id in ("st", "strategies"))
            if name in self.active or not known:
                return False
            runs = runs or name in VALUES  # For example sorted(rows, key=...)
        elif isinstance(value, ast.keyword):
            runs = runs or value.arg == "ids"
        elif isinstance(value, ast.Attribute) and value.attr in self.active:  # A property
            return False
        return all(self.inert(part, runs) for part in ast.iter_child_nodes(value))

    def loading(self, node):
        """Loading the file may only define this function or class, whatever it contains."""
        reason = "Loading the file would run new code: " + node.name
        case = node.name.lower().startswith("test") or isinstance(node, ast.ClassDef) and any(
            isinstance(n, FUNCTIONS) and n.name.startswith("test") for n in node.body)
        for mark in node.decorator_list:
            _need(_name(mark) not in self.defined, reason)
            _need((case or _name(mark) in QUIET or _root(mark) in ("unittest", "pytest")) and _name(mark) not in self.active,
                  "This mark runs when the file loads: " + node.name)
            _need(_name(mark) not in self.stops, "This mark can skip the whole file: " + node.name)
            _need(all(map(self.inert, ast.iter_child_nodes(mark))), reason)
        if isinstance(node, FUNCTIONS):
            values = [*ast.iter_child_nodes(node.args), node.returns]
            return _need(all(self.inert(value) for value in values if value is not None), reason)
        _need(not any(isinstance(base, ast.Call) for base in node.bases) and not any(
            _root(k.value) in self.active for k in node.keywords), reason)
        _need(all(map(self.inert, [*node.bases, *(k.value for k in node.keywords)])), reason)
        for part in node.body:
            if isinstance(part, (*FUNCTIONS, ast.ClassDef)):
                _need(part.name not in EAGER, reason)
                self.loading(part)
            else:
                _need(isinstance(part, (ast.Assign, ast.AnnAssign, ast.Pass)) or isinstance(part, ast.Expr)
                      and isinstance(part.value, ast.Constant), reason)
                _need(self.inert(part), reason)

    def addition(self, node, owner):
        """A new statement of the file or of an old class."""
        _need(owner is None or owner.name.startswith("Test") or any(
            isinstance(n, FUNCTIONS) and n.name.startswith("test") for n in owner.body), HELPER + getattr(owner, "name", ""))
        self.clean(node)
        self.added.append(node)
        if isinstance(node, ast.Pass) or isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant):
            return
        if isinstance(node, (*FUNCTIONS, ast.ClassDef)):
            for mark in node.decorator_list:
                if isinstance(mark, ast.Call):
                    _need(all(option.arg not in (None, "autouse") for option in mark.keywords),
                          "This mark can affect the old tests: " + node.name)
                for option in mark.keywords if _called(mark) in ("fixture", "yield_fixture") else ():
                    if option.arg == "name":
                        _need(isinstance(option.value, ast.Constant), "This fixture can change the old tests: " + node.name)
                        self.fresh(str(option.value.value))
                _need(_name(mark) not in ("fixture", "yield_fixture") or not PLUGIN.fullmatch(node.name),
                      "This fixture can change the old tests: " + node.name)
            self.loading(node)
        if isinstance(node, FUNCTIONS):
            return self.function(node, owner)
        if isinstance(node, ast.ClassDef):
            self.fresh(node.name, owner)
            self.helper(node.name, node, owner)
        elif isinstance(node, (ast.Import, ast.ImportFrom)) and owner is None:
            if isinstance(node, ast.ImportFrom) and node.module == "__future__":
                annotated = any(isinstance(n, ast.AnnAssign) or isinstance(n, ast.arg) and n.annotation
                                or isinstance(n, FUNCTIONS) and n.returns for n in ast.walk(self.old))
                return _need(not annotated and [a.name for a in node.names] == ["annotations"],
                             "This import changes how the old tests run")
            for alias in node.names:
                self.imported(alias, isinstance(node, ast.Import))
        elif isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            targets = [t for target in targets for t in (target.elts if isinstance(target, ast.Tuple) else [target])]
            _need(all(isinstance(t, ast.Name) for t in targets) and node.value is not None and self.inert(node),
                  "Loading the file would run new code. Put it into a new test")
            for target in targets:
                self.fresh(target.id, owner)
                _need(owner is None or target.id not in CASE, "The test runner uses the name: " + target.id)
                self.helper(target.id, node, owner)
        else:
            # Classes below this block would not exist yet when the tests start.
            _need(node is self.new.body[-1] and isinstance(node, ast.If) and not node.orelse and self.dump(node.test) == ast.dump(
                ast.parse("__name__ == '__main__'", mode="eval").body), "Loading the file would run new code. Put it into a new test")

    def function(self, node, owner):
        name = node.name
        if owner is not None and name.startswith("test") and name in self.defined and name not in self.used | self.attributes:
            # The same test name is fine in another class, unless one of them inherits from the other.
            if id(owner) not in self.counts:
                self.counts[id(owner)] = Counter(n.name for n in owner.body if isinstance(n, FUNCTIONS))
            _need(self.counts[id(owner)][name] == 1 and owner.name not in self.parents and not self.parents & self.values
                  and not {_root(base) for base in owner.bases} & self.groups, "The class already has the test: " + name)
            return
        self.fresh(name, owner)
        if owner is not None and not name.startswith("test"):
            _need(name not in CASE, "The test runner uses the name: " + name)
            self.helper(name, node, owner)

    def helper(self, name, node, owner):
        def known(base):
            return (isinstance(base, ast.Name) and base.id in self.cases | {"object"} or isinstance(base, ast.Attribute)
                    and base.attr in BASES and isinstance(base.value, ast.Name) and base.value.id in self.modules)
        if owner is not None and not all(map(known, owner.bases)):
            self.helpers.append((name, node))

    def check(self):
        _need(ast.get_docstring(self.old) in (None, ast.get_docstring(self.new)), CHANGED)
        self.block(self.old.body, self.new.body, None)
        for name, node in self.helpers:
            # In a class of another package an unused name could be one of its hooks.
            _need(any(getattr(n, "id", getattr(n, "attr", getattr(n, "arg", None))) == name
                      for other in self.added if other is not node for n in ast.walk(other)),
                  "Nothing new uses this helper, and its class may call it by itself: " + name)


# Other languages

MARK = r"(?:@[\w.:]+(?:\((?:[^()]|\((?:[^()]|\([^()]*\))*\))*\))?|#\[[^\]]+\]|\[\w[^\]]*\])"
WORDS = (r"(?:(?:public|private|protected|internal|fileprivate|open|final|static|async|suspend|export|default|pub|inline|"
         r"nonisolated|override|data|abstract|sealed|inner|mutating)\s+)*")
HEAD = re.compile(
    r"\s*(?P<marks>(?:%s\s+)*)(?P<words>%s)"
    r"(?:(?:def|func|fun|fn|function)\s+(?:\((?P<receiver>[^()]*)\)\s*|<[^<>()]*>\s*)?(?:[\w<>?]+\.)*(?P<name>\w+[?!]?)\s*[(<:\[]?|"
    r"(?:class|struct|enum|actor|object|record|interface|protocol|trait|module|mod|type)\s+(?P<group>\w+)|"
    r"(?P<call>(?:RSpec\.)?(?:it|test|describe|context|specify|suite|shared_examples(?:_for)?|shared_context)(?:\.(?:each|concurrent|describe|serial|parallel|skip|todo|fixme))*)"
    r"\s*(?:<[^()]*>\s*)?(?:\(|\"\"|\{|do\b|[A-Z]))" % (MARK, WORDS))
# Classes and groups of tests. Everything else that holds a line is a function or a statement.
CONTAINER = re.compile(r"\s*(?:%s\s+)*%s(?:(?:class|struct|enum|actor|object|record|interface|protocol|trait|module|mod|namespace|extension|impl)\b|"
                       r"companion\s+object\b|(?:test\.|RSpec\.)?(?:describe|context|suite|feature|shared_\w+)\b)" % (MARK, WORDS))
TYPE = r"(?!(?:return|new|await|throw|else|yield|delete|using|do|case|goto|override)\b)[\w.]+(?:<[^;=()]*>)?(?:\[\])?[?*&]*"
MEMBER = re.compile(r"\s*(?P<marks>(?:%s\s+)*)(?P<words>%s)(?:<[^<>()]*>\s*)?%s\s+(?P<name>\w+)\s*\(" % (MARK, WORDS, TYPE))
TESTED = re.compile(r"@(?:\w+\.)*(?:Test|ParameterizedTest|RepeatedTest|TestFactory|TestTemplate|Property)\b|"
                    r"[\[,]\s*(?:\w*Fact|\w*Theory|Test|TestCase\w*|TestMethod|DataTestMethod)\b|"
                    r"#\[(?:\w+::)*(?:test|rstest|test_case|quickcheck)\b")
# Swift reads these from any value.
PRINTED = re.compile(r"(?:debugD|errorD|localizedD|d)escription|failureReason|recoverySuggestion|helpAnchor|customMirror|hash\w*|encode")
TESTS = re.compile(r"\b(?:func|fun|def|void)\s+test|(?m:^\s*(?:it|test|describe|context|should|specify)\b)")
CALM = re.compile(r"(?:@(?:MainActor|discardableResult|ViewBuilder|available|Suppress\w*|Composable|Throws|JvmStatic|Nullable|NonNull)\b"
                  r"(?:\([^()]*\))?|#\[(?:allow|inline|derive|cfg\(test\))[^\]]*\]|\s)*")
# Around or instead of the tests of a class, a file or a package.
HOOK = re.compile(r"before|after|set_?up|tear_?down|initiali[sz]e|clean_?up|\brule\b|\w+Rule\b|extension|assembly\s*:|module\s*:|"
                  r"macro_|\bctor\b|autouse", re.I)
# Names that a test runner or a language calls by itself. Most languages demand "override" for that, which is refused.
RUBY = (r"(?:set_?up|tear_?down|before|after)\w*|init\w*|run\w*|name|method\w*|respond\w*|to_(?:s|str|a|ary|h|hash|proc|i|int|f|r|c|sym|json|param|yaml|enum|io|path|regexp)|inspect|class|send|public_send|hash|eql|"
        r"equal|dup|clone|tap|then|freeze|raise|fail|loop|catch|throw|exit|abort|at_exit|require\w*|load|binding|proc|lambda|eval|caller|"
        r"puts|print|pp?|format|sprintf|sleep|rand|srand|gets|system|spawn|fork|trap|warn|Integer|Float|String|Array|Hash|Rational|"
        r"time|assertions?|failures?|errors?|error|passed|skipped|location|metadata|class_name|result_\w+|marshal_\w+|capture_\w+|"
        r"with_info_handler|time_it|message|diff|mu_pp\w*|things_to_diff|exception_details|_?synchronize|expect|skip\w*|flunk|pass|"
        r"(?:assert|refute)(?:_(?:equal|nil|empty|includes|same|match|in_delta|in_epsilon|operator|predicate|raises|send|silent|throws|"
        r"instance_of|kind_of|respond_to|output|mock|path_exists|pattern))?|(?:must|wont)_\w+|self")
RESERVED = {suffix: re.compile(names) for suffix, names in {
    ".rb": RUBY, ".go": "init|main|TestMain", ".swift": "init|deinit",
    ".java": r"(?:setUp|tearDown|before|after)\w*|run|runBare|runTest|setName|suite|finalize|toString|equals|hashCode|clone|getName|"
             r"countTestCases|createResult|fail\w*|assert(?:Equals|True|False|Null|NotNull|Same|NotSame|That)",
    ".cs": "(?:Dispose|Initialize|SetUp|TearDown)\\w*|Finalize|ToString|Equals|GetHashCode"}.items()}
DECLARED = re.compile(r"\b(?:let|var|val|const|function|func|fun|fn|def|class|struct|enum)\s+(?:mut\s+)?(?:\w+\s*(?=[=:;(<{\n]|$)|"
                      r"[({\[][^=(){}\[\]]*[)}\]])|(?<![\w, ])[\w, ]+:=|(?m:^[ \t]*(?:final\s+)?%s\s+\w+\s*=(?!=))" % TYPE)
KEYWORDS = {"let", "var", "val", "const", "function", "func", "fun", "fn", "def", "class", "struct", "enum", "mut", "final"}
CONSTANT = re.compile(r"\s*%s(?:let|const\s+val|const|val|var|static)\s+(?P<names>\w+)\s*(?::(?![:=])[^=]*)?=(?![=>])(?P<value>[\s\S]*)\Z" % WORDS)
FIELD = re.compile(r"\s*%s(?:(?:readonly|const)\s+)?%s\s+(?P<names>\w+)\s*=(?!=)(?P<value>[\s\S]*)\Z" % (WORDS, TYPE))
# A name without a value, or another name for a type
EMPTY = {suffix: re.compile(r"\s*%s(?:%s)\s*;?\s*" % (WORDS, form)) for form, suffixes in {
    r"(?:lateinit\s+)?var\s+(?P<names>\w+)\s*:\s*[\w.<>?!,:\[\] ]+|typealias\s+(?P<other>\w+)\s*=[^{}=]+": (".swift", ".kt", ".kts"),
    r"let\s+(?P<names>\w+)\s*(?::[^={}()]+)?": SCRIPT, r"%s\s+(?P<names>\w+)" % TYPE: TYPED,
    r"type\s+(?P<names>\w+)\s+[^{}=;]+": (".go",)}.items() for suffix in suffixes}
CHANGE = re.compile(r"(?P<lead>[(,]\s*|)(?<![\w.])(?P<name>\w+)(?:[?!]?\.\w+|\[[^\[\]]*\])*\s*(?:[-+*/%&|^]|<<|>>|\*\*|//|\|\||&&|\?\?)?=(?![=>~])")
CHANGER = re.compile(r"(?<![\w.])(?P<name>\w+)\.(?:splice|clear|pop|push|shift|unshift|sort|reverse|fill|"
                     r"remove\w*|delete|append|insert|add\w*)!?\s*[(;\n]")
OBJECT = re.compile(r"\b(?:Object\.(?:assign|define\w+|setPrototypeOf)|Reflect\.\w+)\s*\(\s*(?P<name>\w+)|\bdelete\s+(?P<other>\w+)")
# Names of the test tools, which no test declares.
TOOLS = {"expect", "assert", "test", "it", "describe", "jest", "vi", "require", "global", "globalThis", "window", "process", "console",
         "module", "exports"}
# Ruby code that changes classes while a test runs.
META = re.compile(r"\b(?:alias|undef|BEGIN|END|after_run|(?:alias|define|undef|remove)_\w*method|remove_const|const_set|"
                  r"(?:class|module|instance)_(?:eval|exec)|"
                  r"prepend|refine|singleton_class|self\.(?:inherited|included|extended|prepended|\w+_(?:added|removed|missing)|run\w*|new))\b|"
                  r"\bclass\s*<<|\bdef\s+(?!self\b)\w+\.")
# These reach beyond the test that contains them.
GLOBAL = re.compile(
    r"(?<![\w.])(?:_?exit|quit)\s*\(|\b(?:os|process|System|Environment|Runtime|runtime)\."
    r"(?:_?[Ee]xit|abort|halt)\w*|\bprocess::(?:exit|abort)|\bprocess\.kill\s*\(\s*process|(?<![\w.:])(?m:exit!?\s*(?:\d|$))|(?<![\w.])abort\s*\(|"
    r"#!?\[(?:unsafe\s*\(\s*)?(?:\w+::)*(?:ctor|dtor|global_allocator|panic_handler|no_mangle|export_name|link_section)\b|\bModuleInitializer\b|"
    r"\.(?:only|failing|fails)\b|(?<![\w.])f(?:it|describe|test|context)\s*\(|\b(?:vi|vitest|jest)\.(?:un)?mock\b|"
    r"\.\s*(?:test|it|describe|assert|expect)\s*=(?!=)|\bfocus:\s*true|\bmacro_rules|\bcontinueAfterFailure\s*=(?!\s*false)|"
    r"(?m:^)\s*#(?:if|else|elif|elseif|endif|define|undef|region|pragma|line|error|sourceLocation)\b")
REMARK = re.compile(r"//\s*(?:go:|\+build)|@jest|@vitest|@ts-nocheck|@jsx|^\s*#.*(?:coding|frozen_string_literal)\b", re.I)
# The opening of a table with one case per line, for example "test.each([" or "@Test(arguments: [".
TABLE = re.compile(r"\b(?:test|it|specify)(?:\.\w+)*\.each\s*(?:<[^()]*>\s*)?\(\s*\[\s*\Z|@Test\s*\([^()]*\barguments:\s*\[\s*\Z|"
                   r"@(?:CsvSource|ValueSource)\s*\([\w =]*[\[({]\s*\Z")
GO_TABLE = re.compile(r"\s*(?P<name>\w+)\s*:=\s*(?:\[\]|map\[\w+\])[^()]*\{\s*\Z")
ROW = re.compile(r"(?:\s*(?:(?:-?[\w.]+|\"\"|\.\w+)\s*)?,)+\s*")
DATA = re.compile(r"\s*(?:\[(?:InlineData|TestCase|DataRow)\s*\((?:[^()]|\([^()]*\))*\)\]|#\[(?:case|test_case)(?:::\w+)?\s*\([^()]*\)\])\s*")
# What may build a row or a constant. In Go and C# any function can have a capital letter, elsewhere it is a type.
TYPES = r"(?<![\w.])(?:[A-Z]\w*\.)*[A-Z]\w*|(?<![\w.])(?:listOf|setOf|mapOf|arrayOf|emptyList|emptyMap|\w+ArrayOf)"
MAKES = {".swift": TYPES, ".kt": TYPES, ".kts": TYPES, ".rb": r"\bStruct\.new", ".go": r"\berrors\.New|\bnew|\bmake",
         ".rs": r"(?<![\w:!.])[\w:!.]+", ".cs": r"\bnew(?:\s+[\w.]+)?", ".java": r"\bnew\s+[\w.]+|(?<![\w.])(?:(?:List|Set|Map)\.of|Arrays\.asList)"}
MAKES = {suffix: re.compile(r"(?:%s)\s*(?:<[\w<>, ?\[\]]*>)?\s*\(([^()]*)\)" % MAKES.get(suffix, r"\bnew\s+[\w.]+|\b(?:vi|jest)\.fn|(?<![\w.$])(?:Object\.freeze|"
                                                      r"JSON\.(?:stringify|parse)|path\.(?:join|resolve)|String|Number|BigInt)"))
         for suffix in READABLE}
# A text can call something too. Such a text is marked with a zero.
CALLED = {".rb": r"#\{(?!\s*[A-Z]\w*\s*\})|\A`", ".swift": r"\\#*\((?![^()]*\))", ".cs": r"\{[^{}]*\(", ".java": r"(?!)", ".go": r"(?!)"}
CALLED = {suffix: re.compile(CALLED.get(suffix, r"\$\{(?![^{}()`]*\})")) for suffix in READABLE}
# A function that gets a text without brackets, as in "gql`...`"
TAGGED = re.compile(r"\b(?!(?:typeof|void|in|of|instanceof|new|return|case|await|extends|default|else)\b)([\w$]+)\s*\"\"")
TAGS = {"gql", "graphql", "html", "css", "sql", "raw", "dedent", "outdent", "each"}
# Calls that only register something, so nothing of a new test runs while its file loads.
REGISTER = re.compile(r"(?:function|async|(?:(?:it|test|describe|context|specify|suite)(?:\.\w+)*|(?:test\.)?(?:before|after)\w*))\s*\Z")
# A new type up to its body or an empty line
KIND = re.compile(r"\b(?:class|struct|enum|actor|object|record|interface|protocol|trait|module)\s+(?P<name>[A-Za-z_]\w*)"
                  r"(?P<head>(?:(?!\n\s*\n)[^{}])*)")
# A statement goes on in the next line, or began in the one before.
LEADS = re.compile(r"(?:[-=+?:,|*/%&^<(\[{\\.]|=>|->|\b(?:and|or|not|in|is|as|await|try|return|throw|raise|"
                   r"else|new|if|while|do|typeof|void|when))\s*\Z")
FOLLOWS = re.compile(r"\s*(?:[.?:,(\[`]|&&|\|\||[-+*/=<>] ?|(?:and|or|in|is|as|instanceof|else|catch|finally|while)\b)")
# Languages disagree whether these end a line. The last ones can show the code in another order than it runs.
UNCLEAR = re.compile("[\x00-\x08\v\f\r\x0e-\x1f\x7f\x85\u2028\u2029\u202a-\u202e\u2066-\u2069]")
# Texts that this scanner could end at another place than the language does.
RAW = {".swift": r"\\\"\"\"", ".cs": r"@\$\"|\$@\"|\"\"\"", ".kt": r"\\\"\"\"", ".kts": r"\\\"\"\"", ".java": r"\\\"\"\"|\\u",
       ".rb": r"<<[~-]?[\"'`A-Z]|%(?![wi]\[[^\[\]\\#]*\])[qQwWiIrxs]?[^\w\s=]|\?[\"'`]|^=(?:begin|end)\b|^__END__"}


def _pattern(suffix):
    single = r"'(?:[^'\\\n]|\\.)*'" if suffix in SCRIPT | {".rb"} else r"'(?:[^'\\\n]|\\[^'\n]{1,9}|\\')'"
    text = [r'"""[\s\S]*?"""']
    if suffix == ".cs":
        text.append(r'\$?@\$?"(?:[^"]|"")*"')
    if suffix == ".rs":
        text.insert(0, r'\bb?r(?P<hash>#*)"[\s\S]*?"(?P=hash)')
    if suffix == ".swift":
        text.insert(0, r'(?P<hash>#+)"(?:""[\s\S]*?""|[^\n]*?)"(?P=hash)')
    if suffix == ".rb":
        text.append(r"%[wi]\[[^\[\]\\#]*\]")
    text += [r'"(?:[^"\\]|\\[\s\S])*"' if suffix in (".rs", ".rb") else r'"(?:[^"\\\n]|\\.)*"', single, r"`[^`]*`"]
    if suffix in SCRIPT:  # A regular expression, only where no division can stand.
        text.append(r"(?:(?<=[(,=:\[!&|?{};>])|(?<=return))[ \t]*/(?![/*])(?:[^/\\\n\[]|\\.|\[(?:[^\]\\\n]|\\.)*\])+/[a-z]*")
    note = [r"#(?!\{)[^\n]*"] if suffix == ".rb" else [r"/\*[\s\S]*?\*/", r"//(?:[^\n\\]|\\[^\n])*"]
    return re.compile("(?P<note>%s)|(?P<text>%s)" % ("|".join(note), "|".join(text)))


def _clean(text, suffix, keep=None):
    """Drop comments and the content of texts, but keep every line break and what the caller names."""
    def swap(found):
        lines = "\n" * found.group().count("\n")
        kind = "text" if found["note"] is None else "note"
        if kind == keep:
            return found.group()
        if kind == "note":
            return lines
        if found.group()[0] == "`" and suffix not in SCRIPT | {".go", ".rb"}:  # A quoted name in Kotlin or Swift.
            return "q_" + re.sub(r"\W", "_", found.group()[1:-1]) + lines
        return '""' + "\0" * (CALLED[suffix].search(found.group()) is not None) + lines
    return _pattern(suffix).sub(swap, text)


def _reduce(text):
    """The statement without anything inside brackets."""
    before = None
    for _ in range(60):  # Deeper brackets stay in the text, so no caller accepts it.
        if before == text:
            break
        before, text = text, re.sub(r"\([^()\[\]{}]*\)|\[[^()\[\]{}]*\]|\{[^()\[\]{}]*\}", "", text)
    return text


def _running(code):
    """What a script runs while it loads: the statement without the bodies of its functions."""
    pairs, opened = {}, []
    for number, sign in enumerate(code):
        if sign in "([{":
            opened.append(number)
        elif sign in ")]}" and opened:
            pairs[opened.pop()] = number
    kept, number = [], 0
    while number < len(code):
        arrow = code.startswith("=>", number)
        if arrow:
            kept.append("=> ")
            number = re.compile(r"\s*").match(code, number + 2).end()
        if code.startswith("{", number) and (arrow or re.search(r"\)\s*(?::[^(){};=]*)?\Z", "".join(kept[-200:]))):
            number = pairs.get(number, len(code)) + 1
        elif arrow:
            while number < len(code) and code[number] not in ",;)]}":
                number = pairs.get(number, number) + 1
        elif number < len(code):
            kept.append(code[number])
            number += 1
    return "".join(kept)


def _bare_word(value):
    """Is there a word in this Ruby code that could be a call?"""
    return re.search(r"(?<![:\w@$])(?!(?:true|false|nil|new|freeze)\b)[a-z_]\w*\b(?![?!]?:(?!:))", value) is not None


def _texts(text, suffix):
    """Texts that can look a name up: "\\(count) rows", `${count} rows` or the name alone."""
    return [found["text"] for found in _pattern(suffix).finditer(text) if found["text"] and (
        re.search(r"[{]|\\\(|\$", found["text"]) or re.fullmatch(r"[\"'`][\w.]+[\"'`]", found["text"]))]


def _body(text):
    """Does the text end with its only block? Another statement could follow on the same line."""
    before, text = None, re.sub(r"\b(?:struct|interface)\s*\{[^{}]*\}", "", text)
    for _ in range(60):
        if before == text:
            break
        before, text = text, re.sub(r"\([^(){}\[\]]*\)|\[[^(){}\[\]]*\]", "", re.sub(r"\{[^(){}\[\]]*\}", "\x01", text))
        text = re.sub(r"([(\[{][^(){}\[\]]*)\x01", r"\1", text)
    return re.search(r"[(){}\[\]]", text) is None and re.fullmatch(r"[^\x01]*\x01?[\s;]*", text) is not None


def _declared(code):
    return {name for found in DECLARED.findall(code) for name in re.findall(r"\w+", re.sub(r"\w+\s*:(?!=)\s*(?=\w)", " ", found))} - KEYWORDS


def _continued(text, suffix):
    """The lines that begin inside a text."""
    found, line, last = set(), 0, 0
    for part in _pattern(suffix).finditer(text):
        line, last = line + text.count("\n", last, part.start()), part.start()
        found.update(range(line + 1, line + 1 + (part["text"] or "").count("\n")))
    return found


def _balanced(code):
    """Does every block of this Ruby code begin and end inside it?"""
    depth, opened = 0, False
    for line in filter(str.strip, re.split(r"[\n;]", code)):
        # Another statement after the end of the first, or a branch of the code around it.
        if opened and not depth or not depth and re.match(r"\s*(?:rescue|ensure|else|elsif|when|in|then)\b", line):
            return False
        ends = len(re.findall(r"(?<![\w.:])end\b(?!:)", line))
        first = re.match(r"\s*end\b", line) is not None
        depth -= first
        if depth < 0:
            return False
        if not re.match(r"\s*def\s+[\w.]+[?!]?\s*(?:\([^()]*\))?\s*=(?!=)", line):
            depth += len(re.findall(r"(?:^|=)\s*(?:def|class|module|if|unless|while|until|for|case|begin)\b|\bdo\b", line))
        depth -= re.match(r"\s*(?:while|until|for)\b.*\bdo\b", line) is not None
        opened = opened or depth > 0
        depth -= ends - first
        if depth < 0:
            return False
    return depth == 0 and (not opened or re.search(r"\bend[\s)}]*\Z", code) is not None)


class _Text:
    """Lines with their brackets, indentation and the line that each one belongs to."""

    def __init__(self, text, suffix):
        self.lines, self.continued = _clean(text, suffix).split("\n"), _continued(text, suffix)
        self.depth, self.indent, self.owner, self.begin, stack, begin = [0], [], [], [], [], 0
        for number, line in enumerate(self.lines):
            self.depth.append(self.depth[-1] + sum(line.count(c) for c in "([{") - sum(line.count(c) for c in ")]}"))
            wide = line.expandtabs(4)
            # Code behind the end of a longer text belongs to the statement in which the text began.
            begin = begin if number in self.continued else number
            self.begin.append(begin)
            self.indent.append(self.indent[begin] + 1 if begin < number else len(wide) - len(wide.lstrip()))
            if not line.strip():
                self.owner.append(None)
                continue
            while stack and self.indent[stack[-1]] >= self.indent[number]:
                stack.pop()
            self.owner.append(stack[-1] if stack else None)
            stack.append(number)


def _only_marks(text):
    return (re.match(r"\s*(?:@\w|#\[|\[\w)", text) is not None and not text.rstrip().endswith(",")
            and re.fullmatch(r"(?:@[\w.:]+|#|,|\s)*", _reduce(text)) is not None)


class _Edit:
    def __init__(self, prior, current, suffix):
        self.suffix, self.old, self.new = suffix, _Text(prior, suffix), _Text(current, suffix)
        plain = "\n".join(self.old.lines)
        self.words = set(re.findall(r"\w+", " ".join([plain, *_texts(prior, suffix)])))
        self.groups = set(re.findall(r"\b(?:class|struct|interface|protocol|trait|module|typealias)\s+(\w+)", plain))
        self.old_words = re.findall(r"\w+", " ".join([plain, *_texts(prior, suffix)]))
        self.helpers, self.tables, self.places, self.growing = [], {}, None, {}
        # Values and imports of the whole file.
        self.shared = _declared("\n".join(line for n, line in enumerate(self.old.lines) if not self.old.depth[n]))
        for found in re.finditer(r"(?m)^\s*(?:import|use|using)\b([^;\"'`]*)", plain):
            if suffix in SCRIPT:
                self.shared.update(re.findall(r"\w+", found[1].partition("\n\n")[0]))
            else:
                self.shared.update(re.findall(r"\w+", found[1].split("\n")[0])[-1:])
        self.shared -= {"import", "from", "type", "as"}
        self.bare = _clean(current, suffix, "note").split("\n")
        self.raw, before = current.split("\n"), prior.split("\n")
        self.continued = self.new.continued
        self.align(before)
        if self.complete and not self.unchanged():
            # A new block before a similar old one can look like a change of the old one from the front.
            self.align(before, True)
        self.names()

    def names(self):
        """The new names, and those types among them that can run code as soon as somebody makes or reads one."""
        code = re.sub(r"\n\s*\n", "\n\n", "\n".join(line * added for line, added in zip(self.new.lines, self.added)))
        self.recent, self.noisy, parts = _declared(re.sub(r"\bfunc\s*\([^()]*\)", "func", code)), set(), {}
        self.recent |= set(re.findall(r"\btype\s+(\w+)", code))
        # Old types count too, unless the old file already makes one while it loads.
        loads, lines = {}, []
        for number, line in enumerate(self.old.lines):
            owner = self.old.owner[number]
            above = "" if owner is None else self.old.lines[owner]
            loads[number] = owner is None or loads[owner] and (CONTAINER.match(above) is not None or not (
                HEAD.match(above) or self.suffix in TYPED and MEMBER.match(above)))
            if loads[number] and not HEAD.match(line) and not (self.suffix in TYPED and MEMBER.match(line)):
                lines.append(line)
        made = {word for found in MAKES[self.suffix].finditer("\n".join(lines))
                for word in re.findall(r"\w+", found[0][:found.start(1) - found.start()])}
        old = "\n".join(self.old.lines)
        size = len(code)
        code += "\n\n" + re.sub(r"\n\s*\n", "\n\n", old) * any(name not in made for name in re.findall(r"\bclass\s+(\w+)", old))
        for found in KIND.finditer(code):
            if found["name"] in made:
                continue
            head, body = found["head"], ""
            if code.startswith("{", found.end()):
                depth = 0
                for sign in re.finditer(r"[{}]", code[found.end():]):
                    depth += 1 if sign[0] == "{" else -1
                    if not depth:
                        body = code[found.end() + 1:found.end() + sign.start()]
                        break
            parts[found["name"]] = set(re.findall(r"\w+", head + body))
            if found.start() > size:  # An old type may have methods, but no constructor.
                if re.search(r"(?m)\b(?:constructor|initialize|init|%s)\b\s*[({\n]|=[^=\n]*\w\(|^\s*(?:static\s*)?\{" % found["name"], body or found[0]):
                    self.noisy.add(found["name"])
                continue
            self.recent.add(found["name"])
            # A plain data type has only fields with fixed values.
            if self.suffix == ".rb" or re.search(r"[(={\0]", re.sub(r"\([^()\0]*\)", "", head, count=1)) or re.search(r"[({\0]", body) \
                    or self.suffix in SCRIPT and TAGGED.search(body):
                self.noisy.add(found["name"])
        while True:
            more = {name for name, words in parts.items() if name not in self.noisy and words & self.noisy}
            if not more:
                break
            self.noisy |= more
        self.simple = set(parts) - self.noisy

    def align(self, before, back=False):
        """Find the old lines in the new text."""
        self.added, self.place, self.commas = [True] * len(self.raw), {}, set()
        for number in range(len(self.raw) - 1, -1, -1) if back else range(len(self.raw)):
            place, line = len(before) - 1 - len(self.place) if back else len(self.place), self.raw[number]
            kept = 0 <= place < len(before) and line == before[place]
            if not kept and not back and place + 1 < len(before) and line == before[place] + "," and re.match(
                    r"\s*[\])}]", before[place + 1]) and self.raw[number + 1:number + 2] != [before[place + 1]]:
                kept = True  # The last row of a table got a comma, because another one follows.
                self.commas.add(number)
            if kept:
                self.place[place], self.added[number] = number, False
        self.complete = len(self.place) == len(before)

    def unchanged(self):
        """The old lines still mean the same, with the same brackets and block around them."""
        old, new = self.old, self.new
        return all(old.lines[a] + "," * (b in self.commas) == new.lines[b] and old.depth[a] == new.depth[b]
                   and new.owner[b] == (None if old.owner[a] is None else self.place[old.owner[a]])
                   for a, b in self.place.items())

    def fresh(self, name, owner=None):
        _need(name not in self.words, "The old tests already use the name: " + name)
        names = RESERVED.get(self.suffix) if owner is not None or self.suffix in (".rb", ".go") else None
        _need(not (names and names.fullmatch(name)), "The test runner can call this by itself: " + name)

    def title(self, number):
        """The head of a class, which can take several lines."""
        lines = self.new.lines[number:number + 10]
        end = next((n for n, line in enumerate(lines) if "{" in line), 0)
        return " ".join(lines[:end + 1])

    # Where is the addition?

    def before(self, number):
        """The last line of code before this one."""
        return next((n for n in range(number - 1, -1, -1) if self.new.lines[n].strip()), None)

    def after(self, number):
        """The first line of code from this one on, as text."""
        return next((line for line in self.new.lines[number:] if line.strip()), "")

    def opener(self, number):
        """The line with the bracket around this one."""
        return next((n for n in range(number - 1, -1, -1) if self.new.depth[n] < self.new.depth[number]), None)

    def inside(self, number):
        """Does this line belong to a function or a statement, and not only to classes and groups of tests?"""
        new, owner = self.new, self.new.owner[number]
        if new.depth[number] > 0:
            bracket = self.opener(number)
            if bracket is not None and (owner is None or bracket > owner):
                owner = bracket
        while owner is not None:
            line = owner
            if new.lines[owner].strip() == "{":  # The class starts on the line before.
                line = self.before(owner)
            if line is not None and re.match(r"\s*[)\]]", new.lines[line]):  # Its head takes several lines.
                line = self.opener(line)
            if line is None or not CONTAINER.match(new.lines[line]):
                return True
            owner = new.owner[owner]
        return False

    def grows(self, number):
        """A new method can replace a default that an old test got from a helper class. Only a class with tests may grow."""
        new, owner = self.new, self.new.owner[number]
        if owner is not None and re.search(r"\bcompanion\s+object\b", new.lines[owner]):
            owner = new.owner[owner]
        if owner is None:
            return
        if owner not in self.growing:
            title = self.title(self.before(owner) if new.lines[owner].strip() == "{" else owner)
            end = next((n for n in range(owner + 1, len(new.lines)) if new.lines[n].strip() and new.indent[n] <= new.indent[owner]
                        and not re.match(r"\s*[{)]", new.lines[n])), len(new.lines))
            body = "\n".join(line for line, added in zip(new.lines[owner:end], self.added[owner:end]) if not added)
            self.growing[owner] = "" if TESTED.search(body) or TESTS.search(body) or not re.search(
                r"\b(?:class|struct|enum|actor|object|record|interface|protocol|trait|extension|impl|module)\b", title) else title
        _need(not self.growing[owner], HELPER + self.growing[owner].strip()[:60])

    # What may be added?

    def own(self, text):
        """No change of a value or package of the whole file. The old tests can run later."""
        known = (self.shared | TOOLS if self.suffix in SCRIPT else self.shared) - _declared(text)
        for found in OBJECT.finditer(text) if self.suffix in SCRIPT else ():
            name = found["name"] or found["other"]
            _need(name not in known, "An addition changes something that the old tests use: " + name)
        for found in [*CHANGE.finditer(text), *CHANGER.finditer(text)]:
            named = found.groupdict().get("lead") and self.suffix in {".kt", ".kts", ".rb", ".cs", ".swift"}  # An argument name
            _need(named or found["name"] not in known, "An addition changes something that the old tests use: " + found["name"])

    def built(self, value):
        """Is this only made of plain values and new objects? It is loaded before the first test."""
        words = set(re.findall(r"\w+", value))
        if words & self.noisy or self.suffix in SCRIPT and (
                set(TAGGED.findall(value)) - (TAGS - self.recent) or set(re.findall(r"\bnew\s+(\w+)", value)) & self.recent - self.simple) \
                or any(self.recent & set(re.findall(r"\w+", made[0][:made.start(1) - made.start()])) - self.simple
                       for made in MAKES[self.suffix].finditer(value)):
            return "new()"
        for _ in range(4):
            value = MAKES[self.suffix].sub(lambda made: " 0 " + re.sub(r"\b\w+\s*=(?![=>])", " ", made[1]) + " ", value)
        return value if self.suffix != ".rs" else re.sub(r"[;()]", " ", value)

    def case(self, first, stop, text):
        """One more line in a table of separate cases."""
        new = self.new
        above, before = self.opener(first) if new.depth[first] else None, self.before(first)
        if above is None or new.depth[above + 1] != new.depth[first] or not re.search(r"[,\[({]\s*\Z", new.lines[before]):
            return False
        if not TABLE.search(new.lines[above]) and not self.go_table(above):
            return False
        _need(self.suffix != ".go" or re.match(r"\s*\}", self.after(stop)), "A new row of this table has to come last")
        end = "," if re.match(r"\s*[\])}]", self.after(stop)) and not text.rstrip().endswith(",") else ""
        _need(ROW.fullmatch(_reduce(text) + end) and not re.search(r"[\w\])>]!?\s*\(|=>|\+\+|--|\0|(?<![=!<>:])=(?!=)", self.built(text)),
              "A new row may only hold plain values: " + text.strip()[:60].replace("\0", ""))
        self.own(text)
        return True

    def go_table(self, above):
        """Is this the table of a loop with t.Run that ends the test, and of nothing else?"""
        if above not in self.tables:
            found, new = self.suffix == ".go" and GO_TABLE.match(self.new.lines[above]), self.new
            self.tables[above] = False
            if not found or self.old_words.count(found["name"]) != 2:
                return False
            loop = next((n for n, line in enumerate(new.lines) if re.match(
                r"\s*for\b.*\brange\s+%s\s*\{\s*\Z" % found["name"], line)), None)
            if loop is None or new.owner[loop] != new.owner[above]:
                return False
            end = next((n for n in range(loop + 1, len(new.lines)) if new.depth[n + 1] <= new.depth[loop]), loop)
            self.tables[above] = self.after(end + 1).startswith("}") and any(
                new.owner[n] == loop and re.match(r"\s*t\.Run\(", new.lines[n]) for n in range(loop, end))
        return self.tables[above]

    def data(self, start, stop):
        """One more [InlineData(1)] at a test that has such rows."""
        lines = [line for line in self.new.lines[start:stop] if line.strip()]
        before = self.before(start)
        return all(map(DATA.fullmatch, lines)) and re.search(
            r"\[(?:\w*Theory|InlineData|TestCase|DataRow|DataTestMethod)|#\[(?:rstest|case|test_case)",
            (self.new.lines[before] if before is not None else "") + self.after(stop)) is not None

    def whole(self, text, stop):
        """Does the statement end here, whatever the next old line is?"""
        following = self.after(stop)
        if self.suffix == ".cs" and re.search(r"[;}]\s*\Z", text) and re.match(r"\s*\[[A-Z]", following):
            following = ""  # The marks of the next old test
        return not LEADS.search(text) and not FOLLOWS.match(following) and (self.suffix != ".rb" or _balanced(text))

    def glued(self, first, stop):
        """Does a second statement follow that only its indentation joins with the first one?"""
        lines, above, head = self.new.lines, "", HEAD.match("\n".join(self.new.lines[first:stop]))
        begin = first + (head.string.count("\n", 0, head.end()) if head else 0)
        for number in range(begin, stop):
            line = lines[number]
            if number > begin and self.new.depth[number] == self.new.depth[first] and number not in self.continued and re.match(
                    r"\s*(?!(?:extends|implements|permits|throws|where|with|as|satisfies)\b)[\w$@#\"]", line) and not LEADS.search(above):
                return True
            above = line if line.strip() else above
        return False

    def quiet(self, text):
        """Does this script statement call nothing but the test tool while the file loads?"""
        running = re.sub(r"<[\w<>\[\], |.]*>(?=\s*\()", "", _running(text))
        running = self.built(re.sub(r"\([^()]*\)\s*=>", "=>", re.sub(r"\bfunction\s*\*?\s*\w+", "function", running)))
        return not re.search(r"\0|[\])]\s*\.\s*\w+\s*\(", running) and all(
            REGISTER.fullmatch(name) for name in re.findall(r"(?<![\w.$])([\w$][\w$.]*)\s*\(", running))

    def definition(self, first, stop, text, marks):
        """A new function, class or test call that replaces nothing and is no hook around the old tests."""
        head = HEAD.match(text) or self.suffix in TYPED and re.search(r"\{|=>", text) and MEMBER.match(text)
        if not head:
            return False
        found = head.groupdict()
        marks, name, owner = marks + found["marks"], found.get("name"), self.new.owner[first]
        _need(not HOOK.search(marks), "This can change the old tests: " + marks.strip()[:60])
        # In Ruby a lone "private" would hide every old test below it.
        _need("override" not in found["words"] and (self.suffix != ".rb" or "\n" not in found["words"]) and self.whole(text, stop),
              "Unclear new code near: " + text.strip().split("\n")[0][:60])
        self.own(text)
        self.single(first, stop, text, found)
        if found.get("call"):
            # Without a title these skip the whole file or the group around them.
            _need(not re.search(r"\.(?:skip|todo|fixme)\Z", found["call"]) or re.match(
                r"\s*[\w.]+\s*\(\s*\"\"%s" % ("" if found["call"].endswith("todo") else r"\s*,(?!\s*(?:\"\"|true\b))"), text),
                  "This can switch off the old tests: " + text.strip().split("\n")[0][:60])
            return True
        _need(self.suffix != ".rb" or owner is not None or found.get("group") and (TESTS.search(text) or "Test" in text.split("\n")[0]),
              REOPENS + text.strip().split("\n")[0][:60])
        if found.get("group"):
            self.fresh(found["group"])
            return True
        if name.lower().startswith("test") or TESTED.search(marks):
            if name in self.words:
                self.elsewhere(name, first, owner)
            _need(name != "TestMain", "This runs around all tests: TestMain")
            return True
        _need(CALM.fullmatch(marks), "This can change the old tests: " + marks.strip()[:60])
        kind = re.findall(r"\w+", found.get("receiver") or "")[-1:]
        if kind:  # The app can look for a method such as String or Equal.
            suite = name[0].islower() and re.search(r"\bfunc\s*\(\w+\s+\*?%s\)\s*Test" % kind[0], "\n".join(self.old.lines))
            _need(kind[0] in self.recent and kind[0] not in self.words or suite, "Only a new type may get new methods: " + name)
            return True
        self.fresh(name.rstrip("?!"), owner)
        _need(not re.match(r"\s*def\s+self\b", text), "The test runner can call this by itself: " + name)
        if owner is not None and (self.suffix in (".rb", ".java") or self.suffix in SCRIPT and re.search(r"\bclass\b", self.new.lines[owner])):
            self.helpers.append(name.rstrip("?!"))
        return True

    def elsewhere(self, name, first, owner):
        """The same test name is fine in another class, unless one of them inherits from the other."""
        new = self.new
        if owner is not None and new.lines[owner].strip() == "{":
            title = self.title(self.before(owner))
        else:
            title = self.title(owner) if owner is not None else ""
        group = HEAD.match(title)
        if self.places is None:
            self.places = {}
            for number, line in enumerate(new.lines):
                for word in set(re.findall(r"\w+", line)):
                    self.places.setdefault(word, []).append(number)
            self.mixed = {new.owner[n] for n, line in enumerate(new.lines) if re.match(r"\s*(?:include|extend|prepend)\b", line)}
        _need(group and group["group"] and not (self.groups - {group["group"]}) & set(re.findall(r"\w+", title))
              and owner not in self.mixed and "typealias" not in self.words
              and all(re.search(r"(?:\b(?:def|func|fun|fn|void|function)\s+|\)\s*)%s\s*[(<{]?" % re.escape(name), new.lines[n])
                      and new.owner[n] != owner for n in self.places[name] if n != first), "The old tests already use the name: " + name)

    def single(self, first, stop, text, found):
        """Only one statement, and nothing of its body runs while the file loads."""
        line = text.strip().split("\n")[0][:60]
        unclear, loads = "Unclear new code near: " + line, "This runs before the old tests: " + line
        call, group = found.get("call"), found.get("group")
        if self.suffix == ".rb":
            _need(_balanced(text), unclear)
            _need(not call or self.plain_title(text), loads)
            if group:
                self.group(first, stop)
        else:
            rest = _reduce(text)
            _need(";" not in rest.rstrip().rstrip(";") and not self.glued(first, stop), unclear)
            if call:
                _need(self.suffix in SCRIPT and re.fullmatch(r"\s*[\w.]+\s*(?:<[^()]*>\s*)?(?:\"\"\s*)*;?\s*", rest), unclear)
                _need(self.quiet(text), loads)
            _need(call or not group or _body(text) or re.match(r"\s*(?:export\s+)?type\b", text), unclear)
            if group and self.suffix in SCRIPT:
                # A static member, a computed name or the parent of a class is worked out at once.
                _need(not re.search(r"(?m)\bstatic\s*\{|\bstatic\s[^(){}=]*=(?!\s*(?:-?[\d.]+|\"\"|true|false|null)\s*(?:[;}]|$))|(?:^|[{};)])\s*(?:(?:async|static|get|set)\s+|\*\s*)*\[|^\s*@|"
                                    r"\bextends\s+[^{]*(?:\(|\"\")|^\s*(?:export\s+)?module\b", _running(text)), loads)
                _need(not re.match(r"[\w\s]*\benum\b", text) or self.quiet(text), loads)
            elif not group and not call:
                _need(_body(text) or self.suffix in (".kt", ".kts") and re.search(r"\)\s*(?::[^={]*)?=", text.split("\n")[0]), unclear)
        if call and re.search("describe|context|suite|shared", call):
            self.group(first, stop)

    @staticmethod
    def plain_title(text):
        """The words behind describe, it or let are worked out while the file loads."""
        title = re.split(r"\bdo\b|\{", re.sub(r"\A\s*[\w.!]+", "", text), maxsplit=1)[0]
        return "\0" not in title and not _bare_word(title.replace("=>", ","))

    def group(self, first, stop):
        """The body of a new describe block or Ruby class runs while the file loads, so before all old tests."""
        new, number, ruby = self.new, first + 1, self.suffix == ".rb"
        line, several = new.lines[first], stop - first > 1
        # Code on the first line would escape the check of the lines below.
        _need(ruby and re.match(r"\s*(?:class|module)\b", line) and re.fullmatch(
            r"\s*\w+\s+[\w:]+(?:\s*<\s*(?:[\w:]+|Struct\.new\([^()]*\)))?\s*%s" % ("" if several else r";\s*end\s*"), line)
              or several and re.search(r"(?:[{(\[,]|=>|\bdo(?:\s*\|[^|]*\|)?|\"\")\s*\Z", line)
              or not several and re.fullmatch(r"\s*[\w.]+\(.*(?:=>|\))\s*\{\s*(?:(?:it|test)\((?:[^()]|\((?:[^()]|\([^()]*\))*\))*\))?;?\s*\}\s*\)+;?\s*",
                                              line)
              or re.search(r"\.(?:skip|todo)\b", line), "Give every test of a new group its own line")
        while number < stop - 1:
            if not new.lines[number].strip():
                number += 1
                continue
            end = self.statement(number, stop) or stop
            text = "\n".join(new.lines[number:end])
            loads = "This runs before the old tests. Put it into a new test or a hook: " + text.strip().split("\n")[0][:60]
            head, closing = HEAD.match(text), re.fullmatch(r"\s*(?:end\b|[})\];]+)\s*", text)
            hook = re.match(r"\s*(?:(?:test\.)?(?:before|after)\w*\b|test\.(?:use|slow|setTimeout|skip|fixme|describe\.configure)\b)", text)
            if head:
                self.single(number, end, text, head.groupdict())
            elif closing or re.match(r"\s*(?:let|var)\s+\w+\s*(?::[^=]*)?;?\s*\Z", text):
                pass
            elif ruby:
                _need(self.fixed(number, end, text) or _balanced(text) and self.plain_title(text) and re.match(
                    r"\s*(?:(?:before|after|around|setup|teardown)\b|let!?\s*\(|subject\b|(?:include|extend)\w*\s|it_behaves_like\b|"
                    r"attr_\w+\s|(?:private|public|protected|module_function)\s*\Z)", text), loads)
            else:
                _need(hook and ";" not in _reduce(text).rstrip().rstrip(";") and self.quiet(text) or self.fixed(number, end, text), loads)
            number = end

    def extension(self, text):
        """New members of a type under new names."""
        impl = self.suffix == ".rs" and re.match(
            r"\s*impl(?:<[^<>]*>)?\s+(?:[\w:]+(?:<[^<>]*>)?\s+for\s+)?(?P<kind>[A-Z]\w*)(?:<[^<>]*>)?\s*\{", text)
        if impl:  # Members of a new type are nothing that the old tests know.
            return impl["kind"] in self.recent - self.words and _body(text)
        if self.suffix in (".kt", ".kts") and "companion" not in self.words:
            body = re.fullmatch(r"\s*(?:private\s+)?companion\s+object\s*\{([\s\S]*)\}\s*", text)
            fixed = body and re.sub(r"(?m)^\s*(?:private )?const val \w+(?:: \w+)? = [^()\n]*$", "", body[1])
            if body and _body(text) and not re.search(r"\b(?:val|var|init|by)\b", _reduce(fixed)):  # Only functions and fixed values
                for name in _declared(body[1]):
                    self.fresh(name)
                return True
        if self.suffix != ".swift" or not re.match(r"\s*(?:(?:private|fileprivate)\s+)?extension\s+[\w.]+\s*(?::[\w\s,.]*)?\{", text):
            return False
        _need(_body(text) and not re.search(r"\b(?:init|subscript|operator|typealias)\b|\bfunc\s*[^\w\s`]|\boverride\b|@objc", text)
              and not any(HOOK.search(mark) for mark in re.findall(r"@\w+", text)), "Unclear new members: " + text.strip().split("\n")[0][:60])
        kind = re.search(r"extension\s+([\w.]+)", text)[1]
        _need(kind not in self.groups or TESTS.search(text) or TESTED.search(text), HELPER + "extension " + kind)
        for name in _declared(text) | set(re.findall(r"\bfunc\s+(\S+?)\s*[(<]", text)):
            self.fresh(name)
            _need(not PRINTED.fullmatch(name), "The app can use this by itself: " + name)
        return True

    def fixed(self, first, stop, text):
        """A fixed value, a new object or a script function."""
        found = self.suffix in EMPTY and EMPTY[self.suffix].fullmatch(text)
        if found and not self.glued(first, stop):
            return found["names"] or found.groupdict().get("other")
        found = CONSTANT.match(text) or self.suffix in TYPED and FIELD.match(text) or self.suffix == ".rb" and re.match(
            r"\s*(?P<names>[A-Z]\w*)\s*=(?!=)(?P<value>[\s\S]*?)(?:\.freeze)?\s*\Z", text)
        if self.suffix == ".swift":  # Nothing of a computed property runs before somebody reads it.
            found = found or re.fullmatch(r"\s*(?:private\s+)?var\s+(?P<names>\w+)\s*:[^={;]*(?P<value>)\{[\s\S]*\}\s*", text)
            if found and not found["value"]:
                return found["names"] if _body(text) else None
        if not found or re.search(r"\boverride\b", text) or self.suffix != ".rb" and self.glued(first, stop):
            return None
        value = found["value"].strip().rstrip(";").rstrip()
        if self.suffix == ".rb":  # A line break ends the statement.
            value = value.replace("=>", ",")
            if "\n" in _reduce(value) or _bare_word(value) or "\0" in value:
                return None
        if self.suffix in SCRIPT:
            value = _running(re.sub(r"<[\w<>\[\], |]*>", "", value))
            if re.fullmatch(r"\s*(?:async\b\s*)?\w*\s*(?::[^=,;]*)?=>\s*", _reduce(value)):  # It runs only when a new test calls it.
                return found["names"]
            value = re.sub(r"(?:\basync\s*)?(?:\([^()]*\)|\b\w+)\s*=>", " 0 ", value)
            value += " new()" * (re.search(r"\b(?:valueOf|toString|Symbol|await)\b", text) is not None)
        value = self.built(value)
        return None if not value.strip() or re.search(r"[\w\])>]!?\s*\(|[;`\0]|=", value) else found["names"]

    def constant(self, first, stop, text):
        if self.suffix == ".go" and re.match(r"\s*(?:const|var)\s*\(\s*\n", text):  # A block of them
            rows = [(n, row) for n, row in enumerate(text.split("\n"), first) if n > first and row.strip() not in ("", ")")]
            for number, row in rows:
                part = re.match(r"\s*(\w+)", row)
                _need(part and (text.lstrip().startswith("const") or self.fixed(number, number + 1, "var " + row.strip())), INSIDE)
                self.fresh(part[1])
            return bool(rows)
        if self.suffix == ".rb" and re.match(r"\s*it_behaves_like\s+\"\"", text) and "\n" not in text.strip() and self.plain_title(text):
            return True
        name = self.whole(re.sub(r"\?\s*\Z", "", text) if self.suffix == ".swift" else text, stop) and self.fixed(first, stop, text)
        if self.suffix == ".rb" and not name:  # Its block runs when a test asks for the name.
            found = re.match(r"\s*let\(:(\w+)\)\s*(?:do\b|\{)", text)
            name = found and _balanced(text) and re.fullmatch(r"\s*let\s*(?:do\b[\s\S]*\bend\s*)?", _reduce(text)) and found[1]
        if name:
            _need(self.suffix != ".rb" or self.new.owner[first] is not None, REOPENS + name)
            self.fresh(name, self.new.owner[first])
        return bool(name)

    def imported(self, first, text):
        """An import that brings only new names. Loading a package runs its code, as in a new test file."""
        raw = _clean("\n".join(self.raw[first:first + text.count("\n") + 1]), self.suffix, "text")
        raw = re.sub(r"\s+", " ", raw).strip().rstrip(";").rstrip()
        above = self.new.owner[first]
        opening = self.new.lines[above].strip() if above is not None else ""
        if self.inside(first) and not (self.new.depth[first] == 1 and re.fullmatch(
                r"import (?:\(|(?:type )?\{)", opening)):
            return False
        name, names = r"[A-Za-z_]\w*", None
        if self.suffix in SCRIPT:
            if re.fullmatch(r"import (?:type )?\{", opening):
                names = re.fullmatch(r"(?:type )?((?:%s as )?%s),?" % (name, name), raw)
            elif raw.startswith("const"):
                names = re.fullmatch(r"const (%s|\{(?: ?%s ?(?:: ?%s ?)?,?)+\}) = require\([\"'][^\"']+[\"']\)" % (name, name, name), raw)
                if names:  # In "{ a: b }" only b is a new name here.
                    for part in re.findall(r"\w+\b(?! ?:)", names[1]):
                        self.fresh_import(part)
                    return True
            else:
                names = re.fullmatch(r"import (?:type )?((?:%s|\* as %s|\{[^{}*]*\})(?:, ?\{[^{}*]*\})?) from [\"'][^\"']+[\"']" % (name, name), raw)
        elif self.suffix == ".go":
            if re.fullmatch(r"import \(", opening):
                raw = "import " + raw
            names = re.fullmatch(r"import (?:(%s) )?\"(?:[\w.\-]+/)*?([\w\-]+?)(?:[/.]v\d+)?\"" % name, raw)
            if names and names[1] != "_":
                self.fresh_import(names[1] or names[2])
                return True
            return False
        elif self.suffix == ".swift":
            return re.fullmatch(r"(?:@testable )?import [\w]+", raw) is not None
        elif self.suffix == ".java" and re.fullmatch(r"import [\w.]+\.\*", raw):
            return True
        elif self.suffix == ".cs":
            return re.fullmatch(r"using [\w.]+", raw) is not None and not raw.startswith("using static")
        elif self.suffix in {".java", ".kt", ".kts"}:
            names = re.fullmatch(r"import (?:static )?(?:%s\.)+(%s(?: as %s)?)" % (name, name, name), raw)
        elif self.suffix == ".rs":
            names = re.fullmatch(r"(?:pub )?use (?:%s::)*(%s(?: as %s)?|\{[^{}*]*\})" % (name, name, name), raw)
        if not names:
            return False
        for part in re.findall(r"\w+", re.sub(r"\btype\b|%s(?:::%s)*(?:::| as )" % (name, name), " ", names[1])):
            self.fresh_import(part)
        return True

    def fresh_import(self, name):
        _need(name not in self.words, "The old tests already use the name: " + name)

    # Read the additions

    def statement(self, first, stop):
        """The end of the statement that starts here, or 0 if it does not end inside the addition."""
        new, end = self.new, first + 1
        while True:
            if min(new.depth[first + 1:end + 1]) < new.depth[first]:
                return 0
            following = next((n for n in range(end, stop) if new.lines[n].strip()), None)
            if new.depth[end] > new.depth[first]:
                if following is None:
                    return 0
            elif following is None or not (new.indent[following] > new.indent[first] or new.indent[following] == new.indent[first]
                                           and re.match(r"\s*(?:[{)\]}]|end\b|\.\w)", new.lines[following])):
                return end
            end = following + 1

    def waiting(self, start):
        """Is this place inside an old statement, or between a definition and the marks above it?"""
        new = self.new
        last = self.before(start)
        if last is None:
            return False
        if re.search(r"(?:[-=+?|*/%&^<\\.]|(?<!\))->|\b(?:and|or|not|is|as|await|try|return|throw|raise))\s*\Z", new.lines[last]):
            return True
        first = last
        while first and new.depth[first] > new.depth[last + 1]:
            first -= 1
        return _only_marks("\n".join(new.lines[first:last + 1]))

    def accepted(self, start, stop):
        """Read one addition statement by statement."""
        new, marks = self.new, ""
        number = next((n for n in range(start, stop) if new.lines[n].strip()), None)
        # An edit of a text that was already there, for example expected output.
        _need(not any(n in self.continued and not self.added[new.begin[n]] for n in range(start, stop)), "The addition is inside an old text")
        # A comma behind the old last row is fine if another row follows.
        _need(start - 1 not in self.commas or number is not None and self.case(
            number, self.statement(number, stop) or stop, "\n".join(new.lines[number:self.statement(number, stop) or stop])), CHANGED)
        if number is None:
            # Go compares the output of an example with its last comment.
            above = next((line for line in reversed(self.raw[:start]) if re.match(r"func\b|\}", line)), "")
            _need(self.suffix != ".go" or not above.startswith("func Example") or not "".join(self.raw[start:stop]).strip(), INSIDE)
            return
        if self.data(start, stop):
            return
        _need(not self.waiting(start), "The addition is inside an old statement")
        inside, following = self.inside(number), self.after(stop)
        _need(not FOLLOWS.match(following) or re.match(r"\s*[(\[]", following), "The addition is inside an old statement")
        while number < stop:
            if not new.lines[number].strip():
                number += 1
                continue
            end = self.statement(number, stop)
            _need(end, INSIDE if inside else "The addition does not end before the old code")
            text = "\n".join(new.lines[number:end])
            if not marks and (self.case(number, end, text) or self.imported(number, text)):
                pass
            elif inside:
                raise _Refused(INSIDE)
            elif _only_marks(text):
                self.grows(number)
                marks += text + "\n"
            else:
                self.grows(number)
                _need(self.definition(number, end, text, marks) or not marks and (
                    self.constant(number, end, text) or self.extension(text)),
                      "This would run while the file loads. Put it into a new test or a new file: " + text.strip().split("\n")[0][:60])
                marks = ""
            number = end
        _need(not marks, "New marks change the old test below them")

    def comments(self, start, stop):
        """Block comments must open and close inside the addition, on lines without code. Some languages nest them."""
        raw = self.bare[start:stop]
        parts = [part for line in raw for part in re.findall(r"/\*|\*/", re.sub(r"^\s*//.*", "", line))]
        _need(parts == ["/*", "*/"] * (len(parts) // 2) and not any(
            re.search(r"/\*|\*/", line) and self.new.lines[n].strip() for n, line in enumerate(raw, start)), "Unclear comment in the addition")

    def check(self):
        _need(self.complete and self.unchanged(), CHANGED)
        lines = [n for n, more in enumerate(self.added) if more]
        texts = "\n".join(self.new.lines[n] for n in lines)
        found = GLOBAL.search(texts)
        found = found or self.suffix == ".rb" and META.search(texts)
        _need(not found, "An addition can end, limit or replace the tests: " + (found.group().strip() if found else ""))
        # A lone quote means that this text cannot be read reliably, for example in a pattern or in markup.
        _need(not re.search(r"[\"'`]", re.sub(r"(?<=[<&( ,])'\w+\b(?!')", "", texts.replace('""', ""))), "Unclear quotes in the addition. "
              "Change the text or put it into a new file")
        raw = RAW.get(self.suffix)
        _need(not any(REMARK.search(self.raw[n]) or raw and (self.new.lines[n].strip() or self.suffix in (".rb", ".java"))
                      and re.search(raw, self.raw[n]) for n in lines), "Unclear text or remark in the addition, for example a here document. "
              "Put it into a new file")
        for number in lines:  # This remark belongs to the next line of code.
            _need("@ts-ignore" not in self.raw[number] and "@ts-expect-error" not in self.raw[number] or self.added[next(
                (n for n in range(number + 1, len(self.raw)) if self.new.lines[n].strip()), number)], "This remark changes the old line below it")
        start, count = 0, len(self.raw)
        while start < count:
            if not self.added[start]:
                start += 1
                continue
            stop = start
            while stop < count and self.added[stop]:
                stop += 1
            if self.suffix != ".rb":
                self.comments(start, stop)
            # Equal lines at both ends allow several readings of one insertion, for example "}" or a mark.
            reason, helpers = None, len(self.helpers)
            for shift in range(20):
                if shift and (start < shift or self.added[start - shift] or start - shift in self.commas
                              or self.raw[start - shift] != self.raw[stop - shift]
                              or self.new.depth[start - shift] != self.new.depth[stop - shift]):
                    raise reason
                try:
                    self.accepted(start - shift, stop - shift)
                    break
                except _Refused as error:
                    if reason is None or "inside an old statement" in str(reason):  # Another reading can say more.
                        reason = error
                    del self.helpers[helpers:]
            else:
                raise reason
            start = stop
        added = "\n".join(self.raw[n] for n in lines)
        for name in self.helpers:
            _need(len(re.findall(r"\b%s\b" % re.escape(name), added)) > 1,
                  "Nothing new uses this helper, and its class may call it by itself: " + name)


GROWN = [re.compile(form) for form in (
    r"(?m)^(?P<head>import\s+(?:type\s+)?(?:\w+\s*,\s*)?)\{(?P<names>[\w\s,]*)\}(?P<from>\s*from\s*(?:\"[^\"\n]*\"|'[^'\n]*');?)",
    r"(?m)^(?P<head>(?:const|let|var)\s+)\{(?P<names>[\w\s,:]*)\}(?P<from>\s*=\s*require\((?:\"[^\"\n]*\"|'[^'\n]*')\);?)",
    r"(?m)^(?P<head>[ \t]*(?:pub\s+)?use\s+[\w:]+::)\{(?P<names>[\w\s,:]*)\}(?P<from>;)")]


def _grown_imports(prior, current, suffix):
    """A test of a new function often extends an import. Read "import { a, b }" as "{ a }" plus a new name."""
    known, texts = set(re.findall(r"\w+", prior)), [_continued(text, suffix) for text in (prior, current)]

    def key(found):
        return re.sub(r"\s+", " ", found["head"] + found["from"])

    def names(found):
        return {" ".join(name.split()) for name in found["names"].split(",") if name.strip()}

    def shrink(found):
        was = old.get(key(found))
        if not was or current.count("\n", 0, found.start()) in texts[1]:
            return found[0]
        more = names(found) - names(was)
        return was[0] if names(was) <= names(found) and all(
            re.fullmatch(r"(?:type )?(?:\w+ as )?\w+|\w+ ?: ?\w+", n) and re.findall(r"\w+", n)[-1] not in known for n in more) else found[0]

    for form in GROWN[:2] if suffix in SCRIPT else GROWN[2:]:
        old = {key(found): found for found in form.finditer(prior) if prior.count("\n", 0, found.start()) not in texts[0]}
        current = form.sub(shrink, current)
    return current


def _entries(text):
    """Recorded output of Jest as names with their whole entries."""
    found, name, lines = {}, None, []
    for line in text.split("\n"):
        if name is None:
            if not line.startswith("exports[`"):
                _need(not line.strip() or line.startswith("//"), "Unknown format of recorded output")
                continue
            name, lines = line.partition("`] =")[0], []
            _need(name not in found and name != line, "Two entries of recorded output have one name")
        lines.append(line)
        if re.search(r"(?<!\\)`;\Z", line) and (len(lines) > 1 or line.count("`") > 3):
            _need(len(re.findall(r"(?<!\\)`", "\n".join(lines))) == 4, "Two entries of recorded output share a line")
            found[name], name = lines, None
    _need(name is None and found, "Unknown format of recorded output")
    return found


def findable(names):
    """Count the files that an import could mean. Python also searches below folders of its search path."""
    found = Counter()
    for name in names:
        path = PurePosixPath(name)
        if path.suffix in (".py", ".pyc", ".pyd", ".so"):
            parts = (*path.parts[:-1], path.name.split(".")[0])
            parts = parts[:-1] if parts[-1] == "__init__" else parts
            found.update(parts[i:] for i in range(len(parts)))
        elif path.suffix in SCRIPT or path.suffix in (".json", ".node"):
            stem = re.sub(r"\.(?:ios|android|native|web|windows|macos)\Z", "", str(path.with_suffix("")))
            found[stem] += 1
            if stem.endswith("/index"):
                found[stem[:-len("/index")]] += 1
    return found


def same_neighbors(old, new, file):
    """In another folder the same text can load other code through a relative import or its own path."""
    if PurePosixPath(old).parent == PurePosixPath(new).parent:
        return True
    if file.stat().st_size > 2 * 1024**2:
        return False
    return not re.search(rb"(?m)[\"'`]\.{1,2}/|^\s*(?:from|import)\s+\.|__(?:file|dirname|filename|name|package|path)|import\.meta",
                         file.read_bytes())


def follow(text, test, moved, found=()):
    """Point the imports of a test at files that only got another name, so that the old test can be compared.

    The caller guarantees that each pair in "moved" has the same content, so the test still checks the same code.
    "found" counts what an import could mean before and now. With a second candidate nobody knows which one loads.
    """
    def unclear(was, now):
        return bool(found) and (found[0][was] != 1 or found[1][now] != 1)

    for old, new in moved:
        was, now = (PurePosixPath(path).with_suffix("").parts for path in (old, new))
        if old.endswith(".py"):
            # src/notes/text.py can be imported as notes.text. Only folders that both names share may be left out.
            for skip in range(min(len(was), len(now))):
                if was[:skip] != now[:skip]:
                    break
                if unclear(was[skip:], now[skip:]):
                    continue
                text = re.sub(r"(?m)^([ \t]*(?:from|import)[ \t]+)%s(?=[ \t]|$)" % re.escape(".".join(was[skip:])),
                              lambda found: found[1] + ".".join(now[skip:]), text)
        elif PurePosixPath(old).suffix in SCRIPT:
            folder = posixpath.dirname(test)

            def path(found):
                target = posixpath.normpath(posixpath.join(folder, found[3]))
                if target not in (old, "/".join(was)) or unclear("/".join(was), "/".join(now)):
                    return found[0]
                to = posixpath.relpath(new if target == old else "/".join(now), folder or ".")
                return found[1] + found[2] + (to if to.startswith(".") else "./" + to) + found[2]
            text = re.sub(r"(\bfrom\s*|\bimport\s*\(?\s*|\brequire\(\s*)([\"'])(\.{1,2}/[^\"'\n]+)\2", path, text)
    return text


def weaker(prior, current, suffix):
    """Say why this edit of a test file could change or switch off an old test. An empty answer means that it only adds."""
    prior, current = (text.replace("\r\n", "\n") for text in (prior, current))
    try:
        _need(prior.count("\n") + current.count("\n") <= 60000, "The file is too long")
        # Patterns would need the square of its length for such a gap.
        _need(not re.search(r"[ \t]{1000}", current) and all(line.count("/[") < 500 for line in current.split("\n")),
              "The file has a very long gap or many regular expressions in one line")
        _need(not UNCLEAR.search("\n".join(set(current.split("\n")) - set(prior.split("\n")))), "Control characters in the addition")
        if suffix in (".py", ".pyi"):
            coding = [re.findall(r"(?m)^[ \t]*#.*coding[:=].*", "\n".join(text.split("\n")[:2])) for text in (prior, current)]
            _need(coding[0] == coding[1], "Another encoding of the file")
            _Python(prior, current).check()
        elif suffix == ".snap":
            old, new = _entries(prior), _entries(current)
            _need(all(new.get(name) == lines for name, lines in old.items()), "Recorded output of an old test changed")
        else:
            _need(suffix in READABLE, "Loomix cannot read additions in this language. Put new tests into a new file")
            _Edit(prior, _grown_imports(prior, current, suffix) if suffix in SCRIPT | {".rs"} else current, suffix).check()
    except _Refused as refused:
        return str(refused)
    except RecursionError:
        return "The file is nested too deeply"
    return ""
