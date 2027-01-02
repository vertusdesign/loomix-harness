"""Profile discovery, local skill installation and optional project guidance."""

import hashlib
import os
import re
import sys
import uuid
from contextlib import nullcontext
from pathlib import Path

import flow
from lanes import finder
import workspace as ws
from workspace import need, safe

# CLI names, session hints, destination group, default project instructions.
AGENTS = {
    "codex": (("codex",), ("CODEX_THREAD_ID",), "shared", "AGENTS.md"),
    "claude": (("claude",), ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT"), "claude", "CLAUDE.md"),
    "gemini": (("gemini",), ("GEMINI_CLI",), "shared", "GEMINI.md"),
    "antigravity": (("agy", "antigravity"), (), "antigravity", "AGENTS.md"),
    "opencode": (("opencode",), ("OPENCODE",), "opencode", "AGENTS.md"),
    "orca": (
        ("orca-ide", "orca"),
        ("ORCA_WORKTREE_PATH", "ORCA_WORKSPACE_NAME", "ORCA_CLI_COMMAND"),
        "shared",
        None,
    ),
}
TARGETS = {
    "shared": ".agents/skills/loomix-harness",
    "claude": ".claude/skills/loomix-harness",
    "antigravity": ".gemini/config/skills/loomix-harness",
    "opencode": ".config/opencode/skills/loomix-harness",
}
LEGACY_TARGETS = {key: path.replace("/loomix-harness", "/loom-lite") for key, path in TARGETS.items()}
# Keep the lock, backup chain and pending journal shared with 3.x.
STORE = ".loom-lite-installs"
STAMP = ".loom-lite-install.json"
PENDING = "pending.json"

# Do not read arbitrary files from a checkout, even if they have a familiar extension.
FILES = set(
    "examples/render-audit.json examples/ui-stress.json examples/ui-lab.html scripts/ui_probe.js "
    "examples/ads.json examples/ads.csv examples/outreach.json examples/voice.json "
    "examples/pattern-choice.json examples/pattern-loop.json examples/pattern-reviews.json examples/pattern-eval.json "
    "examples/signals.json examples/media-check.json "
    "examples/business.json examples/market-entry.json examples/lite-macos.json examples/lite-wff.json "
    "scripts/motion_player.js scripts/motion_player.css examples/motion.json examples/graphics.json examples/spatial.json "
    "tutorial/precision/card.py tutorial/precision/policy.json tutorial/precision/render.py "
    "tutorial/precision/tests/test_card.py "
    "examples/dependencies.json tutorial/native_checks.py examples/retention.csv examples/retention.srt examples/chapters.txt examples/cuts.txt examples/outliers.json "
    "examples/bills.json examples/bulk.json examples/architecture.json examples/assurance.json examples/capacity.json examples/trials.json "
    "SKILL.md README.md PROFILES.md SOURCES.md ATTRIBUTION.md CHANGELOG.md LICENSE GUIDE.html "
    "agents/openai.yaml scripts/probe.js examples/capture_ui.py skills/loom-ux/SKILL.md "
    "examples/system.json examples/localization.json examples/study.json examples/preflight.json "
    "examples/targets.json examples/impact.json examples/impact-code.json examples/performance-baseline.json "
    "examples/performance-loomix.json examples/routing.json".split()
)
FILES.update(
    f"scripts/{stem}.py"
    for stem in (
        "agent_patterns signals media_check worker check_inputs ui_review voice ads outreach business motion motion_render motion_figma lite lite_stop edits catalogs "
        "turns workarea incremental dependency_graph evidence_store retention outliers timeline actions_policy bills completion bulk watch architecture capacity assurance escalation trials delivery lanes admission precision calibration observation partitions final_scope components component_map necessity resources combine "
        "targets adapter agents benchmark bridges dashboard design execution flow gate github_read journal loom models orca profiles "
        "relay tokens workspace yamleer intake presence prose routing preflight timing receipts "
        "design_system localization study loomix model_policy spend harness escort parallel coordination performance impact"
    ).split()
)
FILES.update(
    f"references/{stem}.md"
    for stem in (
        "patterns recent-research media-check office cli-adapter workers check-inputs test-adapters render-audit ui-stress voice ads outreach business business-models motion motion-toolkit lite "
        "incremental incremental-measurements dependency-graph components audience market decisions direction video browser bulk watch architecture refactor security optimize data-architecture infrastructure capacity model-trials assurance "
        "acceptance agents benchmark bootstrap bridges design engineering execution handoff macos memory orca "
        "plan product-design release research tokens transfer visual wff workflow writing yamleer intake presence routing "
        "targets design-system localization preflight accessibility teams budgets models performance impact delivery admission precision efficiency resources combine turns"
    ).split()
)
FILES.update(
    f"examples/workshop/{name}"
    for name in (
        "design.json exports/notes.json exports/selection.json exports/targets.json palette/after.json "
        "palette/before.json palette/dark.json palette/light.css palette/plan.json palette/spec.json "
        "ui/catalog.json ui/index.html ui/observations.json ui/storyboard.json"
    ).split()
)
FOLDERS = {p.as_posix() for name in FILES for p in Path(name).parents if p != Path(".")}


def register(sub):
    sub.add_parser("host", help="Inspect available tools without launching agents")
    cmd = sub.add_parser("agents", allow_abbrev=False, help="Connect Loomix Harness to agent profiles")
    cmd.add_argument("--agent", choices=sorted(AGENTS), action="append", default=[])
    cmd.add_argument("--apply", action="store_true", help="Apply the reviewed changes")
    group = cmd.add_mutually_exclusive_group()
    group.add_argument(
        "--bind", action="store_true", help="Bind agents to an initialized project"
    )
    group.add_argument("--rollback", action="store_true", help="Restore the previous skill copies")
    group.add_argument("--recover", action="store_true", help="Recover an interrupted profile change")


def _on_path(name, suffixes=None):
    # Do not let a Windows current-directory shim or a relative PATH entry pick the agents.
    if suffixes is None:
        suffixes = (".exe", ".cmd", ".bat", ".com") if os.name == "nt" else ("",)
    for folder in os.environ.get("PATH", "").split(os.pathsep):
        path = Path(folder.strip('"'))
        if not path.is_absolute() or path.drive.startswith("\\\\") or path == Path.cwd():
            continue
        for suffix in suffixes:
            candidate = path / (name + suffix)
            if candidate.is_file() and os.access(candidate, os.X_OK):
                return True
    return False


def _capabilities(embedded):
    try:
        import sqlite3
    except (ImportError, OSError, RuntimeError):
        sqlite = False
    else:
        try:
            db = sqlite3.connect(":memory:")
            try:
                sqlite = db.execute("select 1").fetchone() == (1,)
            finally:
                db.close()
        except (sqlite3.Error, OSError):
            sqlite = False
    try:
        if os.name == "nt":
            from msvcrt import locking as lock
        else:
            from fcntl import flock as lock
    except ImportError:
        lock = None
    spawn = hasattr(os, "fork") or hasattr(os, "posix_spawn") or os.name == "nt"
    return dict(
        python=sys.version_info >= (3, 9),
        sqlite=sqlite,
        locking=callable(lock),
        subprocess=spawn and not embedded,
    )


def host():
    env = os.environ
    termux = bool(env.get("TERMUX_VERSION")) or "/com.termux/" in env.get("PREFIX", "")
    android = sys.platform == "android" or hasattr(sys, "getandroidapilevel") or termux
    system = (
        "android"
        if android
        else {"win32": "windows", "darwin": "macos"}.get(sys.platform, sys.platform)
    )
    found = {}
    for key, (names, hints, group, rules) in AGENTS.items():
        cli = any(_on_path(name) for name in names)
        session = any(bool(env.get(flag)) for flag in hints)
        # Bare "orca" may be a GNOME screen reader or an unrelated Windows executable.
        detected = session or cli
        if key == "orca" and system != "macos":
            detected = (
                session
                or _on_path("orca-ide")
                or (system == "windows" and _on_path("orca", (".cmd",)))
            )
        found[key] = dict(
            cli=cli, session=session, detected=detected, target="~/" + TARGETS[group], rules=rules
        )
    return dict(
        platform=system,
        termux=termux,
        wsl=system == "linux" and bool(env.get("WSL_DISTRO_NAME")),
        python=sys.version.split()[0],
        capabilities=_capabilities(android and not termux),
        tools={
            name: _on_path(name) for name in ("git", "node", "java", "adb", "gradle", "xcodebuild")
        },
        agents=found,
        detected=[key for key, entry in found.items() if entry["detected"]],
    )


def _rules(root, name):
    path = safe(root, name)
    if not path.exists():
        return None
    need(path.is_file() and path.stat().st_size <= 4 * 1024 * 1024, "Check the size of the rule file")
    data = path.read_bytes()
    need(b"\0" not in data, "Use UTF-8 text for rules")
    data.decode("utf-8-sig")
    return data


# Exact pre-3.4 and 3.4 generated blocks remain valid for their original primary file.
LEGACY_BINDINGS = {
    "AGENTS.md": {
        "482d790beaca6f17e5a7776928c6beb611085cd26cf15cfedede333ed5367f57",
        "416e34fa62b67e84794f3691a9deb23a5777b925cd4ecb92093c161c950c568f",
    },
    "AGENTS.override.md": {
        "b14994b4e0cf683115a4449c749fcb35e628b180762699d21ce971b868a7a38f",
        "9e968a9b877adeb465bb723d499cb6beb5efd23832a842f61cd5e28c8adc6345",
    },
}


def _bind(root, selected, apply):
    need(not flow.active(root), "Finish the active task first")
    ws.config(root)
    primary = ws.binding(root)
    need(ws.has_notice(_rules(root, primary) or b""), "Restore the original project binding")
    names = {primary if key == "codex" else AGENTS[key][3] for key in selected} - {None}
    need(names, "Choose the agent that runs this Orca session")
    if "CLAUDE.md" in names and ws.agent_alias(root):
        need(primary == "AGENTS.md", "Resolve the CLAUDE.md alias against the primary binding")
        names.remove("CLAUDE.md")
        names.add(primary)
    if (
        "CLAUDE.md" in names
        and not safe(root, "CLAUDE.md").exists()
        and safe(root, ".claude/CLAUDE.md").is_file()
    ):
        names.remove("CLAUDE.md")
        names.add(".claude/CLAUDE.md")
    changes = {}
    for name in sorted(names - {primary}):
        path = safe(root, name)
        need(
            not any(
                child.name.casefold() == path.name.casefold() and child.name != path.name
                for child in path.parent.iterdir()
            ),
            "Check rule filename casing",
        )
        before = _rules(root, name)
        original = before or b""
        previous = (
            "<!-- loomix-harness:agent-start -->\n"
            f"Read {primary} and follow local and nested rules. "
            "Use the trusted installed loomix-harness skill. Before editing, check "
            ".loom/project.json and run plan with the installed scripts/loomix.py. "
            "Preserve stronger project checks. Verify authority for external actions separately.\n"
            "<!-- loomix-harness:agent-end -->"
        ).encode()
        block = previous.replace(b"Before editing, check",
                                 b"Decide whether acceptance applies first. Only for applicable work check")
        normalized = original.replace(b"\r\n", b"\n")
        markers = ws.binding_markers(normalized)
        if markers:
            need(
                markers == 2 and (
                    block in normalized or previous in normalized or any(
                        hashlib.sha256(match).hexdigest() in LEGACY_BINDINGS[primary]
                        for match in re.findall(
                            rb"<!-- loom-lite:agent-start -->.*?<!-- loom-lite:agent-end -->",
                            normalized, re.S,
                        )
                    )
                ),
                "Review the existing agent binding in " + name,
            )
            continue
        nl = b"\r\n" if b"\r\n" in original else b"\n"
        after = original + (nl * 2 if original else b"") + block.replace(b"\n", nl) + nl
        changes[name] = (before, after)
    if apply:
        written = []
        try:
            for name, (before, after) in changes.items():
                need(_rules(root, name) == before, "Rules changed during the update")
                ws.replace(root, name, after)
                written.append(name)
        except BaseException:
            for name in reversed(written):
                before, after = changes[name]
                if _rules(root, name) == after:
                    if before is None:
                        safe(root, name).unlink()
                    else:
                        ws.replace(root, name, before)
            raise
    import execution
    return dict(
        action="bind", execution=execution.setup(root, ws.config(root)),
        primary=primary,
        selected=selected,
        rules=sorted(names),
        changed=list(changes),
        applied=apply and bool(changes),
        next=["adapt", "plan"],
    )


def _source():
    managed = safe(ws.HOME, STAMP).exists()
    if managed:
        _, record = _inspect(ws.HOME, None)
    for folder, suffixes in (("scripts", (".py", ".js", ".css")), ("references", (".md",))):
        for path in safe(ws.HOME, folder).iterdir():
            if path.suffix.lower() in suffixes:
                need(f"{folder}/{path.name}" in FILES, "Check the trusted Loomix Harness package")
    files = {name: safe(ws.HOME, name).read_bytes() for name in sorted(FILES)}
    signature = ws.digest({key: hashlib.sha256(data).hexdigest() for key, data in files.items()})
    if managed:
        need(record["package"] == signature, "Source changed while staging")
    return files, signature


def _valid_id(key):
    return type(key) is str and bool(re.fullmatch("[0-9a-f]{64}", key))


# Retired content is recognized only inside a stamped backup or destination.
# Both LF and CRLF fingerprints are supported. Never copy it into a new kit.
RETIRED = {
    "458bf5a801c43d0cc318994b205c40c3c5d995868a14c2b726b11ebfb881e638",
    "8a01a87431d22228c2e0b40c16d52f53dfabb34be52290737dc246e0d0c8333b",
    "ce292086a1ead9accc0ca90139824718e7c7140c8a563abef3b45f27707125e0",
    "ee5ff7c1bc4f245d2aee433f25aeb210ba08a9bd514f473a4dbd6fa0cebbfa36",
}


def _inspect(path, group):
    """Validate the whole managed tree before moving it, including unexpected files."""
    if not path.exists():
        return None, None
    error = "Unknown or modified installation. Preserve and review local changes in " + (
        group or "the source"
    )
    stamp = safe(path, STAMP)
    need(stamp.is_file() and stamp.stat().st_size < 2048, error)
    record = ws.read(path, STAMP)
    fields = {"group", "previous", "nonce", "package", "id"}
    need(
        type(record) is dict
        and (set(record) == fields or (
            set(record) == fields | {"layout"} and record["layout"] == "loomix-harness"
        ))
        and record["group"] in TARGETS
        and (group is None or record["group"] == group)
        and _valid_id(record["package"])
        and (record["previous"] is None or _valid_id(record["previous"]))
        and type(record["nonce"]) is str
        and re.fullmatch("[0-9a-f]{32}", record["nonce"]),
        error,
    )
    identifier = record.pop("id")
    need(identifier == ws.digest(record), error)
    hashes = {}

    def walk(folder):
        for item in folder.iterdir():
            name = item.relative_to(path).as_posix()
            if name == STAMP or finder(item):
                continue
            item = safe(path, name)
            if name not in FILES and name not in FOLDERS:
                need(group and re.fullmatch(r"(references/[\w.-]+\.md|tutorial/[\w.-]+\.py)", name)
                     and item.is_file() and item.stat().st_size <= 1024 * 1024
                     and ws.checksum(item) in RETIRED,
                     error + ". Unknown file: " + ascii(name)[1:-1])
            if name in FOLDERS:
                need(item.is_dir(), error)
                walk(item)
            else:
                need(item.is_file(), error)
                hashes[name] = ws.checksum(item)

    walk(path)
    need(
        "SKILL.md" in hashes
        and "scripts/loom.py" in hashes
        and ws.digest(hashes) == record["package"],
        error,
    )
    return identifier, record


def _destination(group, record):
    # A 3.x archive has no layout field. Never take a path from a stamp or journal.
    targets = LEGACY_TARGETS if record and "layout" not in record else TARGETS
    return targets[group]


def _real(home, name):
    """The refusal of a link stands. Say which folder it is, because dotfile managers often link this one."""
    path = home
    for part in name.split("/"):
        path = path / part
        need(not os.path.lexists(path) or not ws.link(path.lstat()),
             "%s is a link. Managed copies need real folders. Replace it with an ordinary folder, then run agents again"
             % path)


def _active(home, group):
    paths = (TARGETS[group], LEGACY_TARGETS[group])
    for path in paths:
        _real(home, path)
    present = [path for path in paths if safe(home, path).exists()]
    need(len(present) <= 1, "Review conflicting Loomix Harness and Loom Lite copies in " + group)
    name = present[0] if present else TARGETS[group]
    key, record = _inspect(safe(home, name), group)
    need(name == _destination(group, record), "Check the managed skill directory in " + group)
    return name, key, record


def _move(src, dst, group, expected):
    need(
        _inspect(src, group)[0] == expected and not dst.exists(),
        "Installation changed during the update",
    )
    if dst.name in ("loom-lite", "loomix-harness"):
        for target in (TARGETS[group], LEGACY_TARGETS[group]):
            need(not safe(dst.parent, Path(target).name).exists(), "Conflicting installation")
    src.rename(dst)


def _recover(home, store, apply):
    pending = safe(store, PENDING)
    need(
        pending.is_file() and pending.stat().st_size < 4096, "Missing or invalid recovery journal"
    )
    changes = ws.read(store, PENDING)
    error = "Check the recovery journal and backups before restoring"
    need(type(changes) is dict and changes and set(changes) <= set(TARGETS), error)
    steps = []
    for group, pair in changes.items():
        need(
            type(pair) is list
            and len(pair) == 2
            and pair[0] != pair[1]
            and all(key is None or _valid_id(key) for key in pair),
            error,
        )
        old, new = pair
        active, current, _ = _active(home, group)
        need(current in (old, new, None), error)
        if current == old:
            continue
        if current:
            stage = safe(store, new)
            need(not stage.exists(), error)
            steps.append((safe(home, active), stage, group, new))
        if old:
            previous = safe(store, old)
            key, record = _inspect(previous, group)
            need(key == old, error)
            target = safe(home, _destination(group, record))
            steps.append((previous, target, group, old))
    if apply:
        for step in steps:
            _move(*step)
        pending.unlink()
    return dict(action="recover", groups=sorted(changes), applied=apply)


def _install(home, store, selected, apply, rollback):
    need(not safe(store, PENDING).exists(), "Inspect interrupted installation with agents --recover")
    files, package = (None, None) if rollback else _source()
    changes, destinations, stages, paths = {}, {}, {}, {}
    for group in sorted({AGENTS[key][2] for key in selected}):
        active, current, record = _active(home, group)
        target = TARGETS[group]
        action = "current"
        if rollback:
            need(current, "No managed installation to roll back in " + group)
            new = record["previous"]
            if new:
                key, backup = _inspect(safe(store, new), group)
                need(key == new, "Check the backup")
                target = _destination(group, backup)
            else:
                target = active
            action = "restore" if new else "deactivate"
        elif record is None or record["package"] != package or active != target:
            action = "update" if current else "install"
            if apply:
                stamp = dict(group=group, previous=current, nonce=uuid.uuid4().hex,
                             package=package, layout="loomix-harness")
                new = ws.digest(stamp)
                stages[group] = dict(stamp, id=new)
        if action != "current":
            if current:
                need(not safe(store, current).exists(), "Conflicting backup")
            if apply:
                changes[group] = [current, new]
                paths[group] = (active, target)
        destinations[group] = dict(
            path="~/" + target,
            action=action,
            agents=[key for key in selected if AGENTS[key][2] == group],
        )
        if active != target:
            destinations[group]["from_path"] = "~/" + active
    if changes:
        for group, stamp in stages.items():
            safe(home, TARGETS[group]).parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            stage = safe(store, stamp["id"])
            stage.mkdir(mode=0o700)
            for name, content in files.items():
                path = safe(stage, name)
                path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                with path.open("xb") as stream:
                    stream.write(content)
            ws.save(stage, STAMP, stamp)
            need(_inspect(stage, group)[0] == stamp["id"], "Incomplete installation")
        ws.save(store, PENDING, changes)
        try:
            for group, (old, new) in changes.items():
                active, target = paths[group]
                if old:
                    _move(safe(home, active), safe(store, old), group, old)
                if new:
                    _move(safe(store, new), safe(home, target), group, new)
            safe(store, PENDING).unlink()
        except BaseException:
            _recover(home, store, True)
            raise
    return dict(
        action="rollback" if rollback else "install",
        selected=selected,
        package=package,
        destinations=destinations,
        applied=bool(changes),
    )


def command(root, a):
    status = host()
    if a.command == "host":
        return status
    selected = sorted(set(a.agent or status["detected"]))
    if a.bind:
        with ws.lease(root) if a.apply else nullcontext():
            return _bind(root, selected, a.apply)
    if a.recover:
        need(not a.agent, "Recovery covers all interrupted changes together")
    elif not selected:
        need(not a.apply, "Select agents with --agent")
        return dict(detected=[], agents=status["agents"], destinations={}, applied=False)
    home = Path.home()
    need(
        home.is_absolute()
        and not home.drive.startswith("\\\\")
        and home.is_dir()
        and not ws.link(home.lstat()),
        "Check the local home directory",
    )
    store = safe(home, STORE)
    from journal import check_private

    check_private(store, True, a.apply)
    with ws.file_lock(safe(store, "install.lock")) if a.apply else nullcontext():
        if a.recover:
            return _recover(home, store, a.apply)
        return dict(
            _install(home, store, selected, a.apply, a.rollback), detected=status["detected"]
        )
