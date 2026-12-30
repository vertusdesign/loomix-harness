"""Check the human-edited source register or export it without network access."""
import argparse
import csv
from datetime import date
from pathlib import Path
import re
import subprocess
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
HOME = "https://github.com/vertusdesign/loomix-harness"
LINK = re.compile(r"\[([^\[\]]+)\]\(([^()\s]+)\)")
PIN = re.compile(r"(https://github\.com/[^/]+/[^/]+)/(?:tree|blob)/([a-f0-9]{40})(?:/|$)")
RECORD = re.compile(r"\[([0-9]+\.[0-9]+\.[0-9]+(?:-rc\.[0-9]+)?|Development) · (\d{4}-\d\d-\d\d)\]\[([a-f0-9]{7,40})\]")
HEADER = "| Source and credit | Upstream | Loomix | Form and use |"


def source_url(url):
    parsed = urlsplit(url)
    return parsed.scheme == "https" and parsed.hostname and parsed.username is None


def parse_row(line, commits, section):
    if not line.startswith("| ") or not line.endswith(" |") or line.count("|") != 5:
        raise ValueError("Check table delimiters")
    sources, upstream, evidence, use = line[2:-2].split(" | ")
    names, credit = sources.split(" · ")
    links = LINK.findall(names)
    if (not credit.strip() or not links or names != ", ".join(f"[{n}]({u})" for n, u in links)
            or any(not source_url(u) for _, u in links)):
        raise ValueError("Check source links and credit")
    name, url = links[0]
    version, day, commit = "Unreleased", "", ""
    if evidence != version:
        record = RECORD.fullmatch(evidence)
        if not record or record[3] not in commits:
            raise ValueError("Check Loomix version, date and commit")
        version, day, key = record.groups()
        date.fromisoformat(day)
        commit = commits[key]
    form, description = use.split(" · ")
    target = LINK.match(description)
    if (not target or not description[target.end():].strip()
            or form not in {"Origin", "Code", "Method", "Pattern", "Format", "Standard", "Reference", "Tool"}):
        raise ValueError("Check form, local link and description")
    label, path = target.groups()
    if not re.fullmatch(r"(?:(?:scripts|references|skills/[\w-]+)/)?[\w.-]+", path) or not (ROOT / path).is_file():
        raise ValueError("Check local path")
    release, _, terms = upstream.partition(" · *")
    if " · *" in upstream and (len(terms) < 2 or not terms.endswith("*")):
        raise ValueError("Check terms")
    terms = terms.removesuffix("*")
    revision, review = "", url
    pin = PIN.match(url)
    if pin:
        project, revision = pin.groups()
        review = f"{project}/compare/{revision}...HEAD"
        compare = f"[{revision[:8]}]({review})"
        for _, related in links[1:]:
            other = PIN.match(related)
            if other and other.groups() != pin.groups():
                raise ValueError("Give each upstream revision its own row")
        if release != compare and not release.endswith(" · " + compare):
            raise ValueError("Compare the recorded upstream revision")
        release = release[:-len(compare)].removesuffix(" · ")
    elif form == "Code" and url.startswith(HOME + "/pull/"):
        link = LINK.fullmatch(release)
        if not link or not re.fullmatch(re.escape(HOME) + "/commit/[a-f0-9]{40}", link[2]):
            raise ValueError("Check contribution commit")
        revision = link[2].split("/")[-1]
        if link[1] != revision[:8]:
            raise ValueError("Check contribution revision")
        release = ""
    if (not revision and not release.strip()) or "[" in release or "]" in release:
        raise ValueError("Check upstream version or use Unpinned")
    return dict(section=section, source=name, credit=credit, upstream_version=release,
                upstream_revision=revision, terms=terms, loomix_version=version, recorded_date=day,
                loomix_commit=commit, form=form, file=path, use=label + description[target.end():],
                source_url=url, related_urls=" ".join(u for _, u in links[1:]), review_url=review,
                evidence_url=HOME + "/commit/" + commit if commit else "")


def read(text):
    _, start, rest = text.partition("\n## Source register\n")
    body, end, _ = rest.partition("\n## Maintaining the register\n")
    if not (start and end):
        raise ValueError("Missing source register headings")
    commits = {}
    for key, sha in re.findall(r"^\[([0-9a-f]+)\]: " + re.escape(HOME) + r"/commit/([0-9a-f]{40})$", body, re.M):
        if key in commits or not sha.startswith(key):
            raise ValueError("Check commit reference " + key)
        commits[key] = sha
    rows = []
    for block in body.split("\n### ")[1:]:
        section, _, table = block.partition("\n\n")
        lines = table.split("\n\n")[0].splitlines()
        if not section.strip() or len(lines) < 3 or lines[:2] != [HEADER, "|---|---|---|---|"]:
            raise ValueError("Check source table in " + section)
        for line in lines[2:]:
            try:
                row = parse_row(line, commits, section)
                if row in rows:
                    raise ValueError("Duplicate record")
                if any(value.lstrip().startswith(("=", "+", "-", "@")) for value in row.values()):
                    raise ValueError("Unsafe spreadsheet cell")
                rows.append(row)
            except ValueError as err:
                raise ValueError(f"{section}, {line[:48]}… {err}") from err
    if not rows or len(rows) != body.count("\n|") - 2 * body.count("\n### "):
        raise ValueError("Check missing or detached source rows")
    return rows


def check_history(rows, history):
    """Match the first-parent record, including merge dates, in a full Loomix clone."""
    dates = dict(line.split() for line in history.splitlines())
    for row in rows:
        commit = row["loomix_commit"]
        if commit and dates.get(commit) != row["recorded_date"]:
            raise ValueError(f"Check {row['source']} date and commit {commit} in the full history")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--history", action="store_true", help="Verify dates in a full local Git checkout")
    parser.add_argument("--csv", type=Path, help="Create a new CSV file for filtering")
    args = parser.parse_args()
    try:
        entries = read((ROOT / "SOURCES.md").read_text(encoding="utf8"))
        if args.history:
            history = subprocess.check_output(
                ["git", "--no-replace-objects", "log", "--first-parent", "--format=%H%x09%cs", "HEAD", "--"],
                cwd=ROOT, timeout=30, encoding="ascii"
            )
            check_history(entries, history)
        if args.csv:
            with args.csv.open("x", encoding="utf-8-sig", newline="") as stream:
                writer = csv.DictWriter(stream, fieldnames=entries[0].keys())
                writer.writeheader()
                writer.writerows(entries)
        print(f"{len(entries)} recorded uses, {len(set(row['review_url'] for row in entries))} review links")
    except (ValueError, OSError, subprocess.SubprocessError) as error:
        parser.error(str(error))
