"""Inventory and admission boundaries in disposable local checkouts."""

import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import agents
import combine
import execution
import lanes
import preflight
import workspace as ws


class Inventory(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.root = self.base / "project one"
        self.root.mkdir()

    def git(self, *args, root=None):
        return lanes.git(root or self.root, "-c", "core.autocrlf=false", "-c", "user.name=Fixture",
                         "-c", "user.email=local@example.invalid", "-c", "commit.gpgsign=false", *args)

    def write(self, name, content="fixture"):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content.encode("utf8"))
        return path

    def test_local_noise_and_git_excludes_do_not_invalidate_a_plan(self):
        self.git("init", "-q")
        self.write(".gitignore", ".env\ndist/\n*.tmp\n.loom/\nAGENTS.md\n")
        self.write(".git/info/exclude", "private.properties\n")
        self.write("app.swift")
        ws.init(self.root, [], "Edit source", None)
        initial = ws.plan(self.root)[0]
        for name in (".env", "dist/a", "dist/b", "source/кирилиця one.tmp",
                     ".claude/settings.local.json", "source/.DS_Store", "private.properties",
                     ".loom/local/cache"):
            self.write(name)
        snapshot = {}
        p = ws.plan(self.root, snapshot=snapshot, report_omitted=True)[0]
        self.assertEqual(p.pop("omitted"), 6)
        self.assertEqual(p, initial)
        self.assertEqual(set(snapshot), {".gitignore", "app.swift", "AGENTS.md",
                                         ws.LOCK, ws.CONFIG, ".loom/.gitignore"})
        self.assertEqual(set(snapshot), set(ws.inventory(self.root, False)))
        self.write(".loom/extra.tmp")
        self.assertNotEqual(ws.plan(self.root)[0]["candidate"], initial["candidate"])
        # A shared settings file joins the candidate. A new rule file also needs adapt.
        before = ws.plan(self.root)[0]
        self.write(".claude/settings.json")
        after = ws.plan(self.root)[0]
        self.assertEqual(after["files"], before["files"] + 1)
        self.assertNotEqual(after["candidate"], before["candidate"])
        self.write("source/CLAUDE.md")
        with self.assertRaisesRegex(ValueError, "drift"):
            ws.plan(self.root)

    def test_indexed_inputs_survive_every_exclusion(self):
        self.git("init", "-q")
        self.write(".gitignore", "dist/\n.env\n")
        kept = [".DS_Store", ".claude/settings.local.json", "dist/checked", ".build/check.py"]
        for name in [*kept, ".build/sidecar", "dist/generated"]:
            self.write(name)
        self.git("add", "-f", "--", *kept)
        self.assertEqual(set(ws.inventory(self.root)), {".gitignore", *kept})
        self.write(".env")
        self.git("add", "-f", "--", ".env")
        with self.assertRaisesRegex(ValueError, "private environment"):
            ws.inventory(self.root, False)

    def test_only_the_root_cache_is_private_and_it_cannot_be_indexed(self):
        self.git("init", "-q")
        source = self.write("Sources/App/.loom/local/Product.swift")
        ws.init(self.root, [], "Change product", None)
        self.write(".loom/.gitignore", "!/local/\n!/local/**\n")
        cache = self.write(".loom/local/record.json")
        with patch.object(lanes, "git", wraps=lanes.git) as calls:
            before = ws.plan(self.root)[0]["candidate"]
            self.assertEqual(calls.call_count, 1)
        cache.write_bytes(b"private")
        self.assertEqual(ws.plan(self.root)[0]["candidate"], before)
        source.write_bytes(b"changed")
        self.assertNotEqual(ws.plan(self.root)[0]["candidate"], before)
        self.git("add", "-f", ".loom/local/record.json")
        for include in (True, False):
            with self.assertRaisesRegex(ValueError, "private .loom/local cache"):
                ws.inventory(self.root, include_ignored=include)
        cache.unlink()
        with self.assertRaisesRegex(ValueError, "private .loom/local cache"):
            ws.inventory(self.root)

    def test_no_git_or_unignored_environment_still_fails(self):
        self.write(".gitignore", ".env\n")
        self.write(".env")
        with patch.object(lanes, "git", side_effect=AssertionError):
            with self.assertRaisesRegex(ValueError, "private environment"):
                ws.inventory(self.root)
        self.git("init", "-q")
        self.write(".gitignore", "!.env\n")
        with self.assertRaisesRegex(ValueError, "private environment"):
            ws.inventory(self.root)

    def test_untrusted_git_directories_cannot_choose_another_inventory(self):
        self.git("init", "-q")
        self.write(".gitignore", "build/\n")
        self.write("build/out")
        self.write("keep")
        other = self.base / "other"
        other.mkdir()
        self.git("init", "-q", root=other)
        (other / ".gitignore").write_bytes(b"keep\n")
        self.git("config", "core.worktree", str(other))
        with patch.dict(os.environ, GIT_DIR=str(other / ".git"), GIT_WORK_TREE=str(other)):
            self.assertEqual(set(ws.inventory(self.root)), {".gitignore", "keep"})
        with patch.object(lanes, "git", side_effect=ValueError("Git failed")):
            with self.assertRaisesRegex(ValueError, "Git failed"):
                ws.inventory(self.root)

    def test_only_a_confirmed_nested_peer_is_excluded(self):
        self.git("init", "-q")
        self.write("source")
        self.git("add", "source")
        self.git("commit", "-qm", "fixture")
        peer = self.root / ".claude/worktrees/peer"
        self.git("worktree", "add", "-q", "--detach", str(peer), "HEAD")
        self.assertEqual(set(ws.inventory(self.root)), {"source"})
        self.assertEqual(set(ws.inventory(peer)), {"source"})
        self.write("copied/.git", (peer / ".git").read_text(encoding="utf8"))
        self.write("copied/important")
        self.write("fake/.git", "gitdir: /fiction/.git/worktrees/peer\n")
        self.write("fake/important")
        self.assertEqual(set(ws.inventory(self.root)), {"source", "copied/important", "fake/important"})
        with self.assertRaisesRegex(ValueError, "Unconfirmed Git worktree"):
            ws.inventory(self.root / "copied")
        oid = self.git("rev-parse", "HEAD:source")
        self.git("update-index", "--add", "--cacheinfo", "100644", oid, ".claude/worktrees/peer/source")
        with self.assertRaisesRegex(ValueError, "overlaps"):
            ws.inventory(self.root)

    def test_ignored_outputs_still_block_clean_checks_and_release_inputs(self):
        self.git("init", "-q")
        self.write(".gitignore", "dist/\n")
        ws.init(self.root, [], "Build", None)
        self.git("add", "-A")
        self.git("commit", "-qm", "fixture")
        policy = {"execution": {"clean": True}}
        execution.qualify(self.root, policy)
        combine.clean(self.root)
        self.write("dist/release")
        with self.assertRaisesRegex(ValueError, "clean isolated"):
            execution.qualify(self.root, policy)
        with self.assertRaisesRegex(ValueError, "ignored candidate"):
            combine.clean(self.root)
        cfg = ws.config(self.root)
        cfg["artifacts"] = ["dist/release"]
        ws.save(self.root, ws.CONFIG, cfg)
        with self.assertRaisesRegex(ValueError, "Missing release artifact"):
            ws.plan(self.root, "release")

    def alias(self, target="AGENTS.md"):
        path = self.root / "CLAUDE.md"
        try:
            path.symlink_to(target)
        except OSError as exc:
            if getattr(exc, "winerror", None) == 1314:
                self.skipTest("Windows symlink privilege unavailable")
            raise
        return path

    def test_agent_alias_binds_link_identity_and_target_bytes(self):
        agent = self.write("AGENTS.md", "Project rules")
        alias = self.alias()
        ws.init(self.root, [], "Edit rules", None)
        files = ws.inventory(self.root)
        self.assertEqual(ws.agent_alias(self.root), "AGENTS.md")
        self.assertEqual(agents._bind(self.root, ["claude"], True)["changed"], [])
        self.assertTrue(alias.is_symlink())
        ws.plan(self.root)
        agent.write_bytes(agent.read_bytes() + b"\nFurther rules\n")
        changed = ws.inventory(self.root)
        self.assertNotEqual(changed["CLAUDE.md"], files["CLAUDE.md"])
        cfg = ws.config(self.root)
        cfg["artifacts"] = ["CLAUDE.md"]
        ws.save(self.root, ws.CONFIG, cfg)
        with self.assertRaisesRegex(ValueError, "Unsafe path"):
            ws.plan(self.root, "release")
        with patch("gate.invoke") as run:
            with self.assertRaisesRegex(ValueError, "Unsafe path"):
                preflight.isolated_check(self.root, {"id": "reader"}, ["CLAUDE.md"], changed, {})
            run.assert_not_called()
        alias.unlink()
        alias.write_bytes(agent.read_bytes())
        self.assertNotEqual(changed["CLAUDE.md"], ws.inventory(self.root)["CLAUDE.md"])

    def test_alias_never_supersedes_an_override(self):
        self.write("AGENTS.md")
        self.write("AGENTS.override.md")
        alias = self.alias()
        ws.init(self.root, [], "Use project override", None)
        with self.assertRaisesRegex(ValueError, "primary binding"):
            agents._bind(self.root, ["claude"], True)
        self.assertTrue(alias.is_symlink())

    def test_external_broken_absolute_indirect_and_private_links_fail(self):
        agent = self.write("AGENTS.md")
        (self.base / "outside").write_bytes(b"external")
        self.write(".loom/local/hidden")
        for target in ("../outside", str(agent), "missing", ".loom/local/hidden", "CLAUDE.md"):
            with self.subTest(target=target):
                alias = self.alias(target)
                with self.assertRaisesRegex(ValueError, "link"):
                    ws.inventory(self.root, False)
                alias.unlink()
        self.alias()
        agent.unlink()
        with self.assertRaisesRegex(ValueError, "link"):
            ws.inventory(self.root)
        agent.symlink_to("../outside")
        with self.assertRaisesRegex(ValueError, "link"):
            ws.inventory(self.root)
