"""Use synthetic host readings and a private runner directory for all scheduling tests."""

from contextlib import ExitStack
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
import resources

NAMES = ["a", "b", "c", "d", "e"]


class Observations(unittest.TestCase):
    def test_documented_settings(self):
        page = (SCRIPTS.parent / "references/resources.md").read_text(encoding="utf8")
        config = json.loads(page.split("~~~json")[1].split("~~~")[0])
        resources.validate(config, {"shortcuts"})
        self.assertEqual(config["resources"].keys(), resources.DEFAULT.keys())

    def test_exact_resource_schema(self):
        resources.validate({}, set())
        resources.validate(dict(resources=dict(max_workers=1, ram_mib_per_worker=1,
                           disk_mib_per_worker=256, wait_seconds=0, gui=["a"])), {"a"})
        for spec in [None, [], {"workers": 2}, {"max_workers": True}, {"max_workers": 5},
                     {"max_workers": 0}, {"ram_mib_per_worker": 0}, {"disk_mib_per_worker": 1.0},
                     {"ram_mib_per_worker": 2**31}, {"wait_seconds": -1}, {"wait_seconds": 61},
                     {"gui": ["b"]}, {"gui": ["a", "a"]}, {"gui": "a"}, {"gui": [{}]}]:
            with self.subTest(spec=spec), self.assertRaises(ValueError):
                resources.validate(dict(resources=spec), {"a"})

    def test_windows_pressure_and_sample_reuse(self):
        readings = [(100, 600), (115, 660), (150, 700), (150, 700)]
        clock = Mock()
        clock.monotonic.return_value = 0
        with patch.object(resources, "time", clock), patch.object(resources, "_sample", None), \
                patch.object(resources, "_times", side_effect=readings) as times:
            self.assertEqual(resources._windows_busy(), 75)
            self.assertEqual(resources._windows_busy(), 75)
            self.assertEqual(times.call_count, 2)
            clock.monotonic.return_value = 0.2
            self.assertEqual(resources._windows_busy(), 12)
            clock.monotonic.return_value = 0.3
            self.assertIsNone(resources._windows_busy())
            clock.sleep.assert_called_once()

    def test_affinity_and_load(self):
        fake = SimpleNamespace(name="posix", sched_getaffinity=lambda pid: {2, 3},
                               getloadavg=lambda: (1.0, 5, 5))
        with patch.object(resources, "os", fake):
            self.assertEqual(resources._processors(), 2)
            self.assertEqual(resources._busy(2), 50)

    def test_disk_uses_tighter_volume_without_creating_a_probe(self):
        usage = [SimpleNamespace(free=n * resources.MIB) for n in (10400, 400)]
        with patch.object(tempfile, "tempdir", "scratch"), \
                patch.object(tempfile, "gettempdir", side_effect=AssertionError), \
                patch.object(resources.shutil, "disk_usage", side_effect=usage) as probe:
            self.assertEqual(resources._disk("checkout"), 400)
            self.assertEqual([c.args[0] for c in probe.call_args_list], ["checkout", "scratch"])


class Pool(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.base = Path(stack.enter_context(tempfile.TemporaryDirectory())).resolve()
        stack.enter_context(patch.dict(os.environ))
        os.environ.pop("LOOMIX_RUNNER_STATE_DIR", None)
        self.root, self.peer = self.base / "checkout", self.base / "linked"
        self.root.mkdir()
        self.peer.mkdir()
        self.pool = self.base / ".loomix-runners-v1"
        stack.enter_context(patch.object(Path, "home", return_value=self.base))
        for name, value in (("_processors", 8), ("_busy", 0), ("_ram", 8192), ("_disk", 8192)):
            setattr(self, name, stack.enter_context(patch.object(resources, name, return_value=value)))

    def lease(self, names=NAMES, **kwargs):
        policy = dict({"wait_seconds": 0}, **kwargs)
        return resources.slots(self.peer, dict(resources=policy), names)

    def test_sandbox_override_is_shared_by_lanes_and_preserves_home(self):
        import lanes
        target = self.base / "sandbox pool"
        with patch.dict(os.environ, LOOMIX_RUNNER_STATE_DIR=str(target)), \
                patch.object(Path, "home", side_effect=AssertionError("home not available")), \
                lanes.heavy(wait=0), self.lease(["a"], gui=["a"]):
            self.assertTrue((target / "heavy.lock").is_file())
            self.assertTrue((target / "worker-0.budget").is_file())
            self.assertEqual(resources.order({"resources": {"gui": ["a"]}}, ["a", "b"]), ["b", "a"])
            with self.assertRaisesRegex(ValueError, "busy"), lanes.heavy(wait=0):
                self.fail()
        self.assertFalse(self.pool.exists())

    def test_invalid_or_missing_override_never_creates_a_second_pool(self):
        cfg = {"resources": {"runner_state_dir": "environment"}}
        resources.validate(cfg, set())
        with self.assertRaisesRegex(ValueError, "LOOMIX_RUNNER_STATE_DIR"), \
                resources.slots(self.root, cfg, ["a"]):
            self.fail()
        for bad in ("", "here", "..", str(self.base / ".." / "other"), self.base.anchor):
            with patch.dict(os.environ, LOOMIX_RUNNER_STATE_DIR=bad), \
                    self.assertRaisesRegex(ValueError, "LOOMIX_RUNNER_STATE_DIR"), self.lease():
                self.fail()
        for bad in (None, False, "checkout", [], str(self.base)):
            with self.assertRaisesRegex(ValueError, "runner_state_dir"):
                resources.validate({"resources": {"runner_state_dir": bad}}, set())
        self.assertFalse(self.pool.exists())

    def test_invalid_project_refuses_checkout_local_fallback(self):
        with self.assertRaisesRegex(ValueError, "Git"), self.lease(runner_state_dir="project"):
            self.fail()
        self.assertFalse(self.pool.exists())
        self.assertFalse(list(self.peer.iterdir()))

    def test_existing_user_content_cannot_become_a_pool(self):
        for folder in (self.peer, self.peer / "docs", self.base / "archive"):
            folder.mkdir(exist_ok=True)
            files = {"worker-0.budget": b"keep", ".worker-orchard.owner": b"keep"}
            for name, payload in files.items():
                (folder / name).write_bytes(payload)
            with patch.dict(os.environ, LOOMIX_RUNNER_STATE_DIR=str(folder)), \
                    self.assertRaisesRegex(ValueError, "runner folder"), self.lease():
                self.fail()
            self.assertEqual({p.name: p.read_bytes() for p in folder.iterdir() if p.is_file()}, files)
        with patch.dict(os.environ, LOOMIX_RUNNER_STATE_DIR=str(self.peer / "new")), \
                self.assertRaisesRegex(ValueError, "runner folder"), self.lease():
            self.fail()
        self.assertFalse((self.peer / "new").exists())

    def test_late_memory_reading_cannot_grant_or_keep_a_lease(self):
        for check in ("preflight", "lease"):
            clock = Mock()
            clock.monotonic.return_value = 0
            policy = dict(wait_seconds=1, ram_mib_per_worker=1024)

            def sample():
                if clock.sleep.called:
                    clock.monotonic.return_value = 1.03
                    return 2048
                return 500

            with patch.object(resources, "time", clock), patch.object(resources, "_ram", sample), \
                    self.assertRaisesRegex(ValueError, "ram_mib.*Wait limit 1s"):
                if check == "preflight":
                    resources.preflight(self.root, {"resources": policy})
                else:
                    with self.lease(["a"], gui=["a"], **policy):
                        self.fail()
            with self.lease(["a"], gui=["a"]):
                pass

    def test_busy_ledger_obeys_zero_wait(self):
        import lanes
        with lanes.lock(self.pool, "worker-ledger"), patch.object(lanes.time, "sleep", side_effect=AssertionError), \
                self.assertRaisesRegex(ValueError, "busy"), self.lease():
            self.fail()

    def test_failed_write_probe_precedes_even_first_readiness_adapter(self):
        import admission
        import lanes
        cfg = dict(checks=[], models=[], resources={}, preflight=dict(
            always=["a"], adapters=[dict(id="a", argv=["{python}", "-V"])]))
        target = self.base / "private"
        real = Path.open

        def refuse(path, *args, **kwargs):
            if path.parent == target:
                raise PermissionError("read only")
            return real(path, *args, **kwargs)

        with patch.dict(os.environ, LOOMIX_RUNNER_STATE_DIR=str(target)), \
                patch.object(Path, "open", refuse), patch("gate.invoke") as run, \
                patch.object(resources.time, "sleep", side_effect=AssertionError), \
                self.assertRaisesRegex(lanes.Denied, "LOOMIX_RUNNER_STATE_DIR") as error:
            admission.readiness(self.root, {"review": False}, cfg)
        run.assert_not_called()
        self.assertNotIn(str(self.base), str(error.exception))
        self.assertFalse(self.pool.exists())

    def test_transient_memory_releases_lanes_and_readiness_retries(self):
        import admission
        import lanes
        clock = Mock()
        clock.monotonic.return_value = 0
        self._ram.side_effect = [100, 2048, 1023, 1024]
        cfg = dict(checks=[], models=[], resources=dict(ram_mib_per_worker=1024, wait_seconds=1))

        def check_sleep(delay):
            with lanes.lock(self.pool, "allocator", 0), lanes.lock(self.pool, "gui", 0), \
                    lanes.lock(self.pool, "waiting-0", 0), lanes.lock(self.pool, "worker-0", 0):
                clock.monotonic.return_value += delay

        clock.sleep.side_effect = check_sleep
        with patch.object(resources, "time", clock):
            result = admission.readiness(self.root, {"review": False}, cfg)
            self.assertEqual(result["capacity"]["ram_mib"], 2048)
            with self.lease(["a"], gui=["a"], wait_seconds=1, estimates={"a": {"ram_mib_per_worker": 1024}}):
                pass
        self.assertEqual(clock.sleep.call_count, 2)

    def test_no_wait_for_unknown_measurements_disk_failure_or_zero_timeout(self):
        self._ram.return_value = 12
        with patch.object(resources.time, "sleep", side_effect=AssertionError):
            with self.assertRaisesRegex(ValueError, "ram_mib"), self.lease(ram_mib_per_worker=1024):
                self.fail()
            with self.assertRaisesRegex(ValueError, "disk_mib"), \
                    self.lease(ram_mib_per_worker=1024, disk_mib_per_worker=9000, wait_seconds=1):
                self.fail()
            self._ram.return_value = None
            with self.assertRaisesRegex(ValueError, "ram_mib"), self.lease(ram_mib_per_worker=1024, wait_seconds=1):
                self.fail()

    def test_preview_limits_and_explicit_minima(self):
        self.assertEqual(resources.ready(self.root, {})["available_workers"], 4)
        for probe, value, limit in [("_processors", 3, 2), ("_busy", 100, 1),
                                    ("_ram", 3100, 3), ("_disk", 1024, 2)]:
            with patch.object(resources, probe, return_value=value):
                self.assertEqual(resources.ready(self.root, {})["available_workers"], limit)
        for key in ("ram", "disk"):
            cfg = dict(resources={key + "_mib_per_worker": 2000})
            with patch.object(resources, "_" + key, return_value=2000):
                self.assertEqual(resources.ready(self.root, cfg)["available_workers"], 1)
            with patch.object(resources, "_" + key, return_value=1999), self.assertRaisesRegex(ValueError, key):
                resources.ready(self.root, cfg)
            with patch.object(resources, "_" + key, side_effect=OSError("unavailable")):
                self.assertEqual(resources.ready(self.root, {})["available_workers"], 1)
                with self.assertRaisesRegex(ValueError, key):
                    resources.ready(self.root, cfg)
        self.assertFalse(self.pool.exists())
        self.assertFalse(list(self.root.iterdir()))
        self.assertNotIn(str(self.base), json.dumps(resources.ready(self.root, {})))

    def test_closed_folder_is_named_and_never_treated_as_busy(self):
        import lanes

        for method, name in (("mkdir", ".loomix-runners-v1"), ("open", "allocator.lock"), ("open", "worker-0.lock")):
            real = getattr(Path, method)

            def refuse(path, *args, **kwargs):
                if path.name == name:
                    raise PermissionError(1, "private path")
                return real(path, *args, **kwargs)

            with (self.subTest(name=name), patch.object(Path, method, refuse),
                  patch.object(resources.time, "sleep", side_effect=AssertionError("waited")),
                  self.assertRaises(lanes.Denied) as error, self.lease(["a"], wait_seconds=30)):
                self.fail()
            self.assertRegex(str(error.exception), r"^Cannot (prepare runner state|write a coordination lock)")
            self.assertNotIn(str(self.base), str(error.exception))

    def test_first_gui_runs_alone_and_releases_after_failure(self):
        gui = ["c", "d"]
        with self.lease(gui=gui) as first:
            self.assertEqual(first["workers"], 2)
        with self.assertRaisesRegex(ValueError, "adapter failed"):
            with self.lease(["c", "d", "e"], gui=gui) as focused:
                self.assertEqual(focused["workers"], 1)
                with self.assertRaisesRegex(ValueError, "busy"), self.lease(["d"], gui=gui):
                    self.fail()
                with self.lease(["a"]) as other:
                    self.assertEqual(other["workers"], 1)
                raise ValueError("adapter failed")
        with self.lease(["d"], gui=gui) as renewed:
            self.assertEqual(renewed["workers"], 1)

    def test_shared_capacity_with_different_worker_costs(self):
        for key in ("disk_mib_per_worker", "ram_mib_per_worker"):
            with self.subTest(key=key), self.lease(["a"], **{key: 6144}):
                with self.lease(**{key: 1024}) as second:
                    self.assertEqual(second["workers"], 2)
                with self.assertRaisesRegex(ValueError, "busy"), self.lease(**{key: 2049}):
                    self.fail()
        with self.lease(max_workers=2) as pair:
            self.assertEqual(pair["workers"], 2)

    def test_falling_capacity_counts_high_numbered_slots(self):
        with ExitStack() as first, ExitStack() as second:
            first.enter_context(resources.slots(self.root, {}, ["a", "b", "c"]))
            second.enter_context(self.lease(["d"]))
            first.close()
            self._busy.return_value = None
            with self.assertRaisesRegex(ValueError, "busy"), self.lease():
                self.fail()
            second.close()
            with self.lease() as serial:
                self.assertEqual(serial["workers"], 1)

    def test_resample_after_wait_and_stop_on_new_shortage(self):
        for free in (2048, 1000):
            with self.subTest(free=free), ExitStack() as first:
                self._ram.return_value = 8192
                first.enter_context(resources.slots(self.root, {}, ["a"]))
                self._busy.return_value = 100
                clock = Mock()
                clock.monotonic.return_value = 0.0

                def finish(delay):
                    first.close()
                    clock.monotonic.return_value += delay
                    self._busy.return_value = 0
                    self._ram.return_value = free

                clock.sleep.side_effect = finish
                with patch.object(resources, "time", clock):
                    pending = self.lease(wait_seconds=1, ram_mib_per_worker=1024)
                    if free < 1024:
                        with self.assertRaisesRegex(ValueError, "ram_mib.*Wait limit 1s"), pending:
                            self.fail()
                        self.assertGreater(clock.sleep.call_count, 1)
                        self.assertAlmostEqual(clock.monotonic.return_value, 1)
                    else:
                        with pending as result:
                            self.assertEqual(result, dict(workers=2, wait_seconds=0.015))
                            clock.sleep.assert_called_once_with(0.015)

    def test_timeout_cannot_start_a_late_job_or_keep_focus(self):
        with ExitStack() as first:
            first.enter_context(resources.slots(self.root, {}, NAMES))
            clock = Mock()
            clock.monotonic.return_value = 0.0

            def delayed_release(delay):
                first.close()
                clock.monotonic.return_value = 1.1

            clock.sleep.side_effect = delayed_release
            with patch.object(resources, "time", clock), self.assertRaisesRegex(ValueError, "busy"):
                with self.lease(["c"], gui=["c"], wait_seconds=1):
                    self.fail()
            clock.sleep.assert_called_once()
            with self.lease(["c"], gui=["c"]) as recovered:
                self.assertEqual(recovered["workers"], 1)

    def test_malformed_active_cost_and_unsafe_paths(self):
        with self.lease(["a"]):
            (self.pool / "worker-0.budget").write_bytes(b"bad")
            with self.assertRaisesRegex(ValueError, "budget"), self.lease():
                self.fail()
        # Unlocked remnants never count as live reservations.
        with self.lease() as all_slots:
            self.assertEqual(all_slots["workers"], 4)
        (self.pool / "gui.lock").mkdir()
        with self.assertRaisesRegex(ValueError, "Unsafe"), self.lease(["a"], gui=["a"]):
            self.fail()

    def test_process_boundary_and_abrupt_exit(self):
        child = """
import os, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import resources
resources._processors = lambda: 8
resources._busy = lambda cores: 0
resources._ram = lambda: 8192
resources._disk = lambda root: 8192
cfg = {"resources": {"gui": ["c"], "wait_seconds": 0}}
assert Path.home().resolve() == Path(sys.argv[2]).resolve()
try:
    with resources.slots(Path.cwd(), cfg, ["c"]):
        raise AssertionError("GUI overlap")
except ValueError as exc:
    assert "busy" in str(exc)
with resources.slots(Path.cwd(), cfg, ["x", "y", "z", "q"]) as grant:
    assert grant["workers"] == 3
    os._exit(17)
"""
        env = dict(os.environ, HOME=str(self.base), USERPROFILE=str(self.base))
        with self.lease(["c"], gui=["c"]):
            result = subprocess.run([sys.executable, "-I", "-B", "-c", child, str(SCRIPTS),
                                     str(self.base)], env=env, cwd=self.root, timeout=10)
            self.assertEqual(result.returncode, 17)
        with resources.slots(self.root, {}, NAMES) as grant:
            self.assertEqual(grant["workers"], 4)
