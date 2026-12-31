"""Could an edit of a test file switch off or change a test that was already there?

An edit passes if it only adds whole new definitions, imports, assertions and local values under new names.
This reads text and does not run anything, so a separate reviewer still has to read the tests.
"""

import re
import unittest

HASHES = {".py", ".pyi", ".pyx", ".rb", ".ex", ".exs"}
PYTHON = {".py", ".pyi", ".pyx"}
SCRIPT = {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".mts", ".cts", ".vue", ".svelte", ".dart", ".php"}
TYPED = {".java", ".cs", ".dart", ".c", ".cc", ".cpp", ".cxx", ".m", ".mm", ".scala"}
# A block of these languages is a function of its own, so "return" ends only the block.
CLOSED = SCRIPT | PYTHON | {".swift", ".java", ".cs", ".go", ".m", ".mm"}
NAMED = PYTHON | {".kt", ".kts", ".rb", ".cs", ".scala", ".php", ".dart", ".swift"}

MARK = r"(?:@[\w.:]+(?:\((?:[^()]|\((?:[^()]|\([^()]*\))*\))*\))?|#\[[^\]]+\]|\[\w[^\]]*\])"
HEAD = re.compile(
    r"\s*(?P<marks>(?:%s\s+)*)(?P<words>(?:(?:public|private|protected|internal|fileprivate|open|final|static|async|suspend|"
    r"export|default|pub|inline|nonisolated|override|data|abstract|sealed)\s+)*)"
    r"(?:(?:def|func|fun|fn|function)\s+(?:\([^()]*\)\s*)?(?P<name>\w+)\s*[(<:\[]?|"
    r"[-+]\s*\([^()]*\)\s*(?P<method>\w+)|"
    r"(?:class|struct|enum|object|record|interface|module|mod)\s+(?P<group>\w+)|"
    r"(?P<call>(?:it|test|describe|context|specify|suite|testWidgets|group)(?:\.(?:each|concurrent))?)\s*(?:\(|\"\"))" % MARK)
TYPE = r"(?!(?:return|new|await|throw|else|yield|delete|using|do|case|goto|override)\b)[\w.]+(?:<[^;=()]*>)?(?:\[\])?[?*&]*"
MEMBER = re.compile(r"\s*(?P<marks>(?:%s\s+)*)(?:(?:public|private|protected|internal|static|final|async)\s+)*"
                    r"%s\s+(?P<name>\w+)\s*\(" % (MARK, TYPE))
IMPORT = re.compile(r"\s*(?:@testable\s+|@_exported\s+)?(?:from\s+(?P<source>[\w.]+)\s+import\s+(?P<names>[^*;]+)|"
                    r"(?:import|using|use|require)\s+(?:type\s+)?(?P<rest>[^;=]+?));?\s*\Z")
ASSERT = re.compile(
    r"\s*(?:(?:try[?!]?|await)\s+)*(?:(?:self|this)\.)?(?:(?:XCT)?[Aa]ssert(?!ions?\b)\w*!?\s*\(|assert\s+[^=\s]|"
    r"#(?:expect|require)\s*\(|expect(?:\.\w+)?\s*\(|(?:Assert|Assertions|assert|require)\."
    r"(?!Pass|Inconclusive|Ignore|Warn|Skip|fail)\w+\s*\(|[\w.]+\s*(?:\([^;=]*\)|\.[\w.]+)*\.(?:assert|should)\w*\s*\()")
RAISES = re.compile(r"\s*(?:async\s+)?with\s+(?:self\.assert\w+|(?:pytest\.)?(?:raises|warns))\s*\(")
LOCAL = re.compile(r"\s*(?:let|const|val|var|final|auto)\s+(?P<names>\w+|\{[^{}=]*\}|\([^()=]*\)|\[[^\[\]=]*\])"
                   r"\s*(?::(?![:=])[^=]*)?=(?![=>])")
SHORT = re.compile(r"\s*(?P<names>\w+(?:\s*,\s*\w+)*)\s*:=")
BOUND = re.compile(r"\s+(?P<names>\w+(?:\s*,\s*\w+)*)\s*(?::(?!=)[^=]*)?=(?!=)")
VALUE = re.compile(r"\s+(?:final\s+)?%s\s+(?P<names>\w+)\s*=(?!=)" % TYPE)
CHANGE = re.compile(r"(?P<lead>[(,]\s*|)(?<![\w.])(?P<name>\w+)(?:\.\w+|\[[^\[\]]*\])*\s*(?:[-+*/%&|^:]|<<|>>|\*\*|//)?=(?![=>~])")

# These reach beyond the test that contains them.
GLOBAL = re.compile(
    r"(?<![\w.])(?:_?exit|quit|setattr|delattr)\s*\(|\b(?:sys|os|process|System|Environment|Runtime|runtime)\."
    r"(?:_?[Ee]xit|abort|halt)\b|\bos\.kill\b|\bprocess\.kill\s*\(\s*process|"
    r"\braise\s+[\w.]*(?:SystemExit|KeyboardInterrupt|SkipTest)|allow_module_level|\.only\b|"
    r"(?<![\w.])f(?:it|describe|test|context)\s*\(|\b(?:vi|jest)\.(?:un)?mock\b|\.\s*(?:test|assert|expect)\w*\s*=(?!=)|"
    r"\bdel\s+\w+\.|\bpytestmark\b|\bpytest_\w+|\bfocus:\s*true|\bprocess\.exit\w*")
REMARK = re.compile(r"//\s*(?:go:build|\+build)|@jest|@vitest|@ts-nocheck|^\s*#.*coding[:=]", re.I)
# These can end or excuse the test that contains them.
EXCUSE = re.compile(r"\b(?:XCT)?skip\w*\s*\(|\bxfail|\bassum\w*\s*\(|\bAssum\w*|ExpectFailure|KnownIssue|\bpending\s*\(|"
                    r"\bTestAborted\w*", re.I)
LEAVE = re.compile(r"\b(?:return|throw|raise|break|continue|yield|exit|goto|next|panic)\b")
HOOK = re.compile(r"before|after|set_?up|tear_?down|initiali[sz]e|clean_?up|fixture\s*\([^()]*(?:autouse|\bname\s*=)", re.I)
MEMBERS = re.compile(r"\s*(?:(?:async\s+)?def\b|class\b|@|\"\"|pass\b|[)\]}]|\w+\s*(?::[^=]*)?=(?!=)(?!.*\.\w+\s*=(?!=)))")
RESERVED = re.compile(r"(?:set_?up|tear_?down|before|after)\w*|init|deinit|main|load_tests|pytest_\w+|__\w+|invoke_?test|"
                      r"test_?(?:class_?|method_?|case_?)?(?:initiali[sz]e|clean_?up|set_?up|tear_?down)|default\w*suite|"
                      r"(?:test_?)?suite", re.I)
CASE = set(dir(unittest.TestCase))
# The opening of a table with one case per line, for example "@pytest.mark.parametrize("a, b", [" or "test.each([".
TABLE = re.compile(r"(?:\bparametrize\s*\([^()]*|\.each\s*\(\s*|\barguments:\s*|@(?:CsvSource|ValueSource)\s*\([\w =]*|"
                   r"^\s*for\b[^=]*?\b(?:in|of)\s+|"
                   r"\b(?:tests|cases|testCases|scenarios|examples)\s*(?::[^=]*)?:?=[^()=]*)[\[({]\s*\Z")
# One old statement over several lines. Nothing can be added between them.
LEADS = re.compile(r"(?:[-=+?|*/%&^<\\.]|(?<!\))->|\b(?:and|or|not|in|is|as|await|try|return|throw|raise))\s*\Z")
FOLLOWS = re.compile(r"\s*(?:\.\w|\?|&&|\|\||[-+*/=] )")
ROW = re.compile(r"\s*(?:-?[\w.]+|\"\"|\.\w+)?\s*,\s*")
# Languages disagree whether these end a line. The last ones can show the code in another order than it runs.
UNCLEAR = re.compile("[\x00-\x08\v\f\r\x0e-\x1f\x7f\x85\u2028\u2029\u202a-\u202e\u2066-\u2069]")


def _pattern(suffix, keep):
    single = r"'(?:[^'\\\n]|\\.)*'" if suffix in HASHES | SCRIPT else r"'(?:[^'\\\n]|\\[^'\n]{1,9}|\\')'"
    text = [r'"""[\s\S]*?"""', r"'''[\s\S]*?'''"] if suffix not in {".go", ".rs", ".java", ".c"} else [r'"""[\s\S]*?"""']
    if suffix == ".cs":
        text.append(r'\$?@\$?"(?:[^"]|"")*"')
    text += [r'"(?:[^"\\]|\\[\s\S])*"' if suffix == ".rs" else r'"(?:[^"\\\n]|\\.)*"', single, r"`[^`]*`"]
    note = [r"#[^\n]*"] if suffix in HASHES else [r"/\*[\s\S]*?\*/", r"//(?:[^\n\\]|\\[\s\S])*"]
    return re.compile("(?P<note>%s)|(?P<text>%s)" % ("|".join(note), "|".join(text)))


def _clean(text, suffix, keep=False):
    """Drop comments and the content of texts, but keep every line break."""
    def swap(found):
        lines = "\n" * found.group().count("\n")
        if found["note"] is not None:
            return lines
        if keep:
            return found.group()
        if found.group()[0] == "`" and suffix not in SCRIPT | {".go"}:  # A quoted name in Kotlin or Swift.
            return "q_" + re.sub(r"\W", "_", found.group()[1:-1])
        return '""' + lines
    return _pattern(suffix, keep).sub(swap, text)


def _reduce(text):
    """The statement without anything inside brackets."""
    before = None
    for _ in range(60):  # Deeper brackets stay in the text, so no caller accepts it.
        if before == text:
            break
        before, text = text, re.sub(r"\([^()\[\]{}]*\)|\[[^()\[\]{}]*\]|\{[^()\[\]{}]*\}", "", text)
    return text


def _names(text, suffix):
    """Names that this code can look up. An attribute of another object or a word in a plain text is none of them."""
    plain = _clean(text, suffix)
    code = re.sub(r"(?<!\bself)(?<!\bthis)\.\s*\w+", " ", re.sub(r"\.{2,}", " ", plain))
    # A text such as "\(count) rows" or f"{count} rows" looks names up too.
    texts = [full for line, full in zip(plain.split("\n"), _clean(text, suffix, True).split("\n"))
             if line != full and re.search(r"\{|\\\(|\$", full)]
    return set(re.findall(r"\w+", " ".join([code, *texts])))


def _continued(text, suffix):
    """The lines that begin inside a text."""
    found, line, last = set(), 0, 0
    for part in _pattern(suffix, True).finditer(text):
        line, last = line + text.count("\n", last, part.start()), part.start()
        found.update(range(line + 1, line + 1 + (part["text"] or "").count("\n")))
    return found


class _Text:
    """Lines with their brackets, indentation and the line that each one belongs to."""

    def __init__(self, text, suffix):
        self.lines = _clean(text, suffix).split("\n")
        self.depth, self.indent, self.owner, stack = [0], [], [], []
        for number, line in enumerate(self.lines):
            self.depth.append(self.depth[-1] + sum(line.count(c) for c in "([{") - sum(line.count(c) for c in ")]}"))
            wide = line.expandtabs(4)
            self.indent.append(len(wide) - len(wide.lstrip()))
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
        self.words = set(re.findall(r"\w+", _clean(prior, suffix, True)))
        self.names, self.scopes = _names(prior, suffix), {}
        self.imports = set(re.findall(r"^\s*import\s+(\w+)", prior, re.M))
        self.raw, before = current.split("\n"), prior.split("\n")
        self.continued = _continued(current, suffix)
        self.added, self.place = [], {}
        for number, line in enumerate(self.raw):
            kept = len(self.place) < len(before) and line == before[len(self.place)]
            self.added.append(not kept)
            if kept:
                self.place[len(self.place)] = number
        self.complete = len(self.place) == len(before)

    def unchanged(self):
        """The old lines still mean the same, with the same brackets and block around them."""
        old, new = self.old, self.new
        return all(old.lines[a] == new.lines[b] and old.depth[a] == new.depth[b]
                   and new.owner[b] == (None if old.owner[a] is None else self.place[old.owner[a]])
                   for a, b in self.place.items())

    def fresh(self, names, known=None, hooks=True):
        """Is each of these names unused so far, and also none that a test runner calls by itself?"""
        python = self.suffix in PYTHON
        return all(name not in (self.words if known is None else known)
                   and not (hooks and (RESERVED.fullmatch(name) or python and name in CASE))
                   for name in re.findall(r"\w+", names))

    def changes(self, text):
        """Does this statement assign to something that the old tests know?"""
        return any(found["name"] in self.words and not (found["lead"] and self.suffix in NAMED)
                   for found in CHANGE.finditer(text))

    def inside(self, number):
        """Is this Python line part of a function? A value in a class can replace its methods."""
        owner = self.new.owner[number]
        while owner is not None and not re.match(r"\s*(?:async\s+)?def\s", self.new.lines[owner]):
            if re.match(r"\s*class\s", self.new.lines[owner]):
                return False
            owner = self.new.owner[owner]
        return owner is not None

    def scope(self, number):
        """The names that the old code of the same function can look up. Outside a function these are all names."""
        new, top, owner = self.new, None, self.new.owner[number]
        while owner is not None:
            line = owner
            if new.lines[owner].strip() == "{":  # The function starts on the line before.
                line = next((n for n in range(owner - 1, -1, -1) if new.lines[n].strip()), owner)
            head = HEAD.match(new.lines[line]) or self.suffix in TYPED and MEMBER.match(new.lines[line])
            found = head.groupdict() if head else {}
            if any(found.get(key) for key in ("name", "method")) or re.match("it|test|specify", found.get("call") or ""):
                top = line
            owner = new.owner[owner]
        if top is None:
            return self.names
        if top not in self.scopes:
            stop = next((n for n in range(top + 1, len(new.lines)) if new.lines[n].strip()
                         and new.indent[n] <= new.indent[top] and new.lines[n].strip() != "{"), len(new.lines))
            self.scopes[top] = _names("\n".join(self.raw[n] for n in range(top, stop) if not self.added[n]), self.suffix)
        return self.scopes[top]

    def case(self, first, text):
        """One more line in a table of cases."""
        new = self.new
        if not new.depth[first] or not ROW.fullmatch(_reduce(text)) or not self.steady(text, text):
            return False
        before = next((new.lines[n] for n in range(first - 1, -1, -1) if new.lines[n].strip()), "")
        if not re.search(r"[,\[({]\s*\Z", before):  # The old line before goes on here.
            return False
        above = next((n for n in range(first - 1, -1, -1) if new.depth[n] < new.depth[first]), None)
        return above is not None and new.depth[above + 1] == new.depth[first] and TABLE.search(new.lines[above]) is not None

    def members(self, first, count):
        """Python runs the body of a class while it loads the file. Accept only functions and values there."""
        new = self.new
        return all(not new.lines[n].strip() or new.depth[n] > new.depth[first] or MEMBERS.match(new.lines[n])
                   or not re.match(r"\s*class\b", new.lines[new.owner[n]]) for n in range(first + 1, first + count))

    def definition(self, first, text, marks):
        """A new function, class or test call that replaces nothing and is no hook around the old tests."""
        head = HEAD.match(text)
        if not head and self.suffix in TYPED and re.search(r"\{|=>", text):
            head = MEMBER.match(text)
        if not head:
            return False
        found = head.groupdict()
        rest = _reduce(text)
        if (HOOK.search(marks + found["marks"]) or "override" in (found.get("words") or "")
                or self.suffix not in HASHES and ";" in rest.rstrip().rstrip(";")):
            return False
        if found.get("group") and self.suffix in PYTHON and not self.members(first, text.count("\n") + 1):
            return False
        if found.get("call"):
            return self.suffix in HASHES or re.fullmatch(r"\s*[\w.]+\s*(?:\"\"\s*)*;?\s*", rest) is not None
        name = found.get("name") or found.get("method") or found.get("group")
        if self.fresh(name):
            return self.suffix != ".go" or name != "TestMain"
        if (RESERVED.fullmatch(name) or found.get("group") or name in CASE
                or not (name.lower().startswith("test") or marks or found["marks"])):
            return False
        # The same test name is fine in another class. Any other use of the name could now mean the new one.
        uses = [n for n, line in enumerate(self.new.lines) if n != first and re.search(r"\b%s\b" % name, line)]
        return all(re.search(r"(?:\b(?:def|func|fun|fn|void|function)\s+|\)\s*)%s\s*[(<{]?" % name, self.new.lines[n])
                   and self.new.owner[n] != self.new.owner[first] for n in uses)

    def value(self, first, text):
        found = LOCAL.match(text) or self.suffix == ".go" and SHORT.match(text) or self.suffix in TYPED and VALUE.match(text)
        if not found and self.suffix in PYTHON | {".rb"} and self.inside(first):
            found = BOUND.match(text)
        if not found or not self.fresh(found["names"], self.scope(first), False):
            return False
        rest = re.sub(r"<[^<>;=]*>", "", _reduce(text[found.end():]))
        return not (self.suffix not in PYTHON | {".go", ".rb"} and "," in rest) and self.steady(text[found.end():], rest)

    def steady(self, text, rest):
        """One statement that neither leaves the old test nor changes what it compares."""
        return not (";" in rest.rstrip().rstrip(";") or EXCUSE.search(text) or self.changes(text)
                    or self.suffix in PYTHON and ":=" in text
                    or LEAVE.search(rest if self.suffix in CLOSED else text))

    def assertion(self, text):
        rest = _reduce(text)
        if RAISES.match(text) and self.suffix in PYTHON:
            return self.steady(text, text)
        return (ASSERT.match(text) is not None and self.steady(text, rest)
                and (re.match(r"\s*assert\s", text) is not None
                     or re.fullmatch(r"\s*(?:(?:try[?!]?|await)\s+)*[#\w.!?]+(?:\s*\.[\w.!?]+)*\s*;?\s*", rest) is not None))

    def imported(self, text):
        found = IMPORT.match(text)
        if not found:
            return False
        names = found["names"] or found["rest"]
        if found["source"] or self.suffix in SCRIPT:
            names = re.sub(r"\bfrom\b[\s\S]*|[(){}]", " ", names)
            names = re.sub(r"\w+\s+as\s+", "", names)
            return bool(names.strip()) and '""' not in names and self.fresh(names, self.names)
        names = re.sub(r"[\w.]+\s+as\s+", "", names).strip()
        root = names.partition(".")[0]
        if self.suffix in PYTHON:
            return all(part.strip().partition(".")[0] in self.imports or self.fresh(part.strip().partition(".")[0], self.names)
                       for part in names.split(","))
        return '""' in names or self.suffix == ".swift" or self.fresh(re.split(r"\W+", names.strip("(){} "))[-1] or root)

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

    def waiting(self, start, stop):
        """Is this place inside an old statement, or between a definition and the marks above it?"""
        new = self.new
        last = next((n for n in range(start - 1, -1, -1) if new.lines[n].strip()), None)
        following = next((line for line in new.lines[stop:] if line.strip()), "")
        if last is None:
            return False
        if LEADS.search(new.lines[last]) or FOLLOWS.match(following):
            return True
        first = last
        while first and new.depth[first] > new.depth[last + 1]:
            first -= 1
        return _only_marks("\n".join(new.lines[first:last + 1]))

    def accepted(self, start, stop):
        """Read one addition statement by statement."""
        new, marks, number = self.new, "", start
        if any(line.strip() for line in new.lines[start:stop]) and self.waiting(start, stop):
            return False
        while number < stop:
            if number in self.continued:  # An edit of a text that was already there, for example expected output.
                return False
            if not new.lines[number].strip():
                number += 1
                continue
            end = self.statement(number, stop)
            if not end:
                return False
            text = "\n".join(new.lines[number:end])
            if self.case(number, text):
                if marks:
                    return False
            elif _only_marks(text):
                marks += text
            elif self.definition(number, text, marks):
                marks = ""
            elif marks or not (self.assertion(text) or self.value(number, text) or self.imported(text)):
                return False
            number = end
        return not marks

    def harmless(self):
        texts = "\n".join(line for line, more in zip(self.new.lines, self.added) if more)
        if (not self.complete or not self.unchanged() or GLOBAL.search(texts) or re.search(r"[\"'`]", texts.replace('""', ""))
                or any(REMARK.search(line) for line, more in zip(self.raw, self.added) if more)):
            return False
        start, count = 0, len(self.raw)
        while start < count:
            if not self.added[start]:
                start += 1
                continue
            stop = start
            while stop < count and self.added[stop]:
                stop += 1
            # Equal lines at both ends allow several readings of one insertion, for example "}" or a decorator.
            for shift in range(20):
                if shift and (start < shift or self.added[start - shift] or self.raw[start - shift] != self.raw[stop - shift]
                              or self.new.depth[start - shift] != self.new.depth[stop - shift]):
                    return False
                if self.accepted(start - shift, stop - shift):
                    break
            else:
                return False
            start = stop
        return True


def _grown_imports(prior, current, suffix):
    """A test of a new function often extends an import. Read "from app import a, b" as "a" plus a new name."""
    form = re.compile(r"(from\s+[\w.]+\s+import\s+)([\w, ]+)()" if suffix in PYTHON else
                      r"(import\s+\{)([\w, ]+)(\}\s*from\s*[\"'][^\"']+[\"'];?)")
    if suffix not in PYTHON | SCRIPT:
        return current
    known = set(re.findall(r"\w+", _clean(prior, suffix, True)))
    old, new = prior.split("\n"), current.split("\n")
    for line in set(old) - set(new):
        was = form.fullmatch(line.rstrip())
        for number, other in enumerate(new) if was else ():
            now = form.fullmatch(other.rstrip())
            if now and (now[1], now[3]) == (was[1], was[3]):
                names, more = ({n.strip() for n in x[2].split(",")} for x in (was, now))
                if names < more and all(re.fullmatch(r"\w+", n) and n not in known for n in more - names):
                    new[number] = line
                    break
    return "\n".join(new)


def weaker(prior, current, suffix):
    """Could this edit of a test file remove, change or switch off an existing test?"""
    prior, current = (text.replace("\r\n", "\n") for text in (prior, current))
    if prior.count("\n") + current.count("\n") > 60000 or UNCLEAR.search("\n".join(set(current.split("\n")) - set(prior.split("\n")))):
        return True
    if suffix == ".snap":
        # Recorded output. A new entry is fine, and a second one under the same name would replace the first.
        edit = _Edit(prior, current, ".js")
        names = [line for line in current.split("\n") if line.startswith("exports[")]
        return not edit.complete or len(set(names)) != len(names)
    return not _Edit(prior, _grown_imports(prior, current, suffix), suffix).harmless()
