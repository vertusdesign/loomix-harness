"""Read-only editorial checks. Return counts and categories, never source passages."""

import re
from collections import Counter
from statistics import median

from intake import read_local

LIMIT = 256 * 1024
MAX_SAMPLES = 12

# Independent scans preserve multiplicity. A changed citation can also change a number.
PROTECTED = {
    "quantity": re.compile(
        r"[+−-]?(?:[$€£₴¥][ \t]?)?\d+(?:[.,:/–-]\d+)*"
        r"(?:[ \t\u00a0]?(?:[%‰$€£₴¥]|°[CFС]?|(?:USD|EUR|GBP|UAH|грн|дол|євро|"
        r"kg|mg|g|km|cm|mm|m|ml|l|ms|s|min|h|кг|мг|г|км|см|мм|м|мл|л|мс|с|хв|год|"
        r"hours?|minutes?|seconds?|days?|днів|дні|день|тисяч\w*|тис|млн|млрд|"
        r"thousand|million|billion|[kmgt]i?b|[кмгт]б)\b))?",
        re.IGNORECASE,
    ),
    "placeholder": re.compile(
        r"\{\{[^{}\n]{1,200}\}\}|\$?\{[^{}\n]{1,200}\}|"
        r"%(?:\([\w.-]+\)|\d+\$)?[sdfi]|%[A-Za-z_]\w*%|\$\d+|\$[A-Za-z_]\w*"
    ),
    "code": re.compile(
        r"```[\s\S]*?```|`[^`\n]+`|</?[A-Za-z][^<>\n]{0,500}>|\b[A-Z]{2,12}[-_]?[0-9]+\b"
    ),
    "link": re.compile(
        r"\]\([^()\n]{1,2048}\)|(?:https?://|mailto:|www\.)[^\s<>\"'\]\)]+", re.IGNORECASE
    ),
    "qualifier": re.compile(
        r"\b(?:not|never|no|without|except|unless|only|can|cannot|must|shall|should|may|"
        r"might|could|required|optional|always|up to|at least|at most|approximately|"
        r"\w+n['’]t|не|ні|ніколи|без|крім|окрім|якщо|лише|тільки|має|може|можуть|"
        r"слід|треба|потрібно|повин\w*|заборонено|обов['’ʼ]язков\w*|завжди|"
        r"до|понад|щонайменше|щонайбільше|приблизно)\b",
        re.IGNORECASE,
    ),
    "attribution": re.compile(
        r"\[(?:\d+|[\^@][^\]\n]{1,120})\]|\b(?:according to|as reported by|source:|"
        r"за даними|за словами|згідно з|джерело:)\s+[^,.;:!?\n]{1,120}",
        re.IGNORECASE,
    ),
}
CUES = {
    "preface": r"it is (?:important|worth) (?:to note|noting) that|варто зазначити,? що|слід відзначити,? що",
    "vague_source": r"experts (?:say|agree|believe)|studies show|експерти (?:кажуть|вважають)|дослідження показують",
    "promotion": r"game[- ]changing|best[- ]in[- ]class|безпрецедентн\w*|революційн\w*",
    "stock_reply": r"hope this helps|сподіваюсь,? це допоможе|сподіваюся,? це допоможе"
                   r"|дайте знати,? якщо|не соромтеся звертатися",
    "vague_conclusion": r"підкреслюючи важливість|демонструючи потенціал"
                        r"|відкриває нові горизонти|underscoring the importance of",
}


def register(sub):
    p = sub.add_parser("prose", allow_abbrev=False, help="Review a draft locally")
    p.add_argument("draft", help="UTF-8 draft file")
    p.add_argument("--original", help="Original for comparison")
    p.add_argument("--sample", action="append", default=[], help="Style sample, repeatable")
    p.add_argument("--holdout", help="Independent holdout text")


def load(root, name):
    try:
        text = read_local(root, name, LIMIT).decode("utf-8-sig")
    except (OSError, ValueError):
        raise ValueError("Check the local UTF-8 file and 256 KiB limit") from None
    if not text.strip() or "\0" in text:
        raise ValueError("Use nonempty UTF-8 text")
    return text.replace("\r\n", "\n").replace("\r", "\n")


def changes(source, draft):
    result = {}
    for category, pattern in PROTECTED.items():
        before, after = (Counter(pattern.findall(text)) for text in (source, draft))
        if before != after:
            result[category] = {
                "removed": sum((before - after).values()),
                "added": sum((after - before).values()),
            }
    return result


def metrics(text):
    text = text.strip()
    sentences = [
        count
        for part in re.split(r"(?<![.!?…])[.!?…]+(?:\s+|$)|\n{2,}", text)
        if (count := len(re.findall(r"\w+(?:[’ʼ'-]\w+)*", part)))
    ]
    return {
        "words": sum(sentences),
        "sentences": len(sentences),
        "median_words": median(sentences) if sentences else 0,
        "questions": len(re.findall(r"\?+", text)),
        "paragraphs": len(re.split(r"\n[ \t]*\n+", text)),
    }


def command(root, a):
    if len(a.sample) > MAX_SAMPLES or (a.holdout is not None and not a.sample):
        raise ValueError("Select 1 to 12 samples for a profile")
    draft = load(root, a.draft)
    cues = {}
    for name, phrase in CUES.items():
        matches = re.finditer(r"\b(?:" + phrase + r")\b", draft, re.IGNORECASE)
        first = next(matches, None)
        if first:
            cues[name] = {
                "count": 1 + sum(1 for _ in matches),
                "first_line": 1 + draft.count("\n", 0, first.start()),
            }
    diff = changes(load(root, a.original), draft) if a.original is not None else None
    result = {
        "attention": bool(cues or diff),
        "cues": cues,
        "changes": diff,
        "draft": metrics(draft),
        "scope": "Editorial hints only. Check meaning, evidence and context manually.",
    }
    if a.sample:
        seen = set()

        def distinct(text):
            key = " ".join(text.casefold().split())
            row = metrics(text)
            if key in seen or not row["words"]:
                raise ValueError("Compare distinct texts containing words")
            seen.add(key)
            return row

        distinct(draft)
        samples = [distinct(load(root, name)) for name in a.sample]
        if a.holdout is not None:
            result["holdout"] = distinct(load(root, a.holdout))
        ranges = {}
        for metric in samples[0]:
            values = [item[metric] for item in samples]
            ranges[metric] = {"low": min(values), "median": median(values), "high": max(values)}
        result["profile"] = {"samples": len(samples), "ranges": ranges}
    return result
