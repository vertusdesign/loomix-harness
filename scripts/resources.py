"""Local observations and cooperative worker leases for reviewed adapters."""

from contextlib import contextmanager, ExitStack
import os
from pathlib import Path
import re
import shutil
import struct
import sys
import tempfile
import time

import lanes
import worker

LIMIT = 4
DEFAULT = dict(max_workers=LIMIT, ram_mib_per_worker=1024, disk_mib_per_worker=512,
               gui=[], browser=[], io=[], short=[], wait_seconds=30)
BOUNDS = dict(max_workers=(1, LIMIT), ram_mib_per_worker=(1, 2**30),
              disk_mib_per_worker=(1, 2**30), wait_seconds=(0, 60))
MIB = 1024**2


def validate(cfg, ids):
    spec = cfg.get("resources", {})
    lanes.require(type(spec) is dict and spec.keys() <= DEFAULT.keys() | {"estimates", "runner_state_dir"},
                  "Invalid resource policy")
    if "runner_state_dir" in spec:
        lanes.require(spec["runner_state_dir"] in ("project", "environment"),
                      "Set runner_state_dir to project or environment")
    for key, (low, high) in BOUNDS.items():
        if key in spec:
            lanes.require(type(spec[key]) is int and low <= spec[key] <= high,
                          "Invalid resource limit for " + key)
    _validate_estimates(spec, ids)
    for key in ("browser", "io", "short"):
        names = spec.get(key, [])
        lanes.require(type(names) is list and all(type(n) is str and n in ids for n in names)
                      and len(set(names)) == len(names), "Use distinct adapter IDs for " + key)
    gui = spec.get("gui", [])
    lanes.require(type(gui) is list and all(type(n) is str and re.fullmatch("[a-z0-9_-]{1,64}", n)
                  and n in ids for n in gui) and len(set(gui)) == len(gui),
                  "Use distinct configured adapter IDs for GUI checks")


def _for_adapter(spec, name):
    limits = spec.get("estimates", {}).get(name)
    return {**spec, **limits} if limits else spec


def _request(spec, name):
    estimate = spec.get("estimates", {}).get(name, {})
    return (_shape(spec, name), estimate)


def _validate_estimates(spec, ids):
    estimates = spec.get("estimates", {})
    lanes.require(type(estimates) is dict and estimates.keys() <= ids, "Check resource estimate IDs")
    for entry in estimates.values():
        lanes.require(type(entry) is dict and entry
                      and entry.keys() <= {"ram_mib_per_worker", "disk_mib_per_worker"},
                      "Specify worker memory or disk in MiB")
        for key, amount in entry.items():
            lanes.require(type(amount) is int and spec.get(key, 1) <= amount <= BOUNDS[key][1],
                          "Keep explicit project minima and use a positive integer in MiB")


def _processors():
    if hasattr(os, "sched_getaffinity"):
        return len(os.sched_getaffinity(0)) or None
    if os.name == "nt":
        import ctypes as ct
        mask, system = ct.c_size_t(), ct.c_size_t()
        if ct.windll.kernel32.GetProcessAffinityMask(ct.c_void_p(-1), ct.byref(mask), ct.byref(system)):
            return bin(mask.value).count("1") or None
        return None
    return os.cpu_count()


def _times():
    import ctypes as ct
    idle, kernel, user = ct.c_uint64(), ct.c_uint64(), ct.c_uint64()
    if not ct.windll.kernel32.GetSystemTimes(ct.byref(idle), ct.byref(kernel), ct.byref(user)):
        raise OSError("Unavailable CPU sample")
    # Kernel time already includes idle time.
    return idle.value, kernel.value + user.value


_sample = None


def _windows_busy():
    global _sample
    prior = _sample
    age = time.monotonic() - prior[0] if prior else None
    if prior and 0 <= age < 0.04:
        return prior[2]
    if prior and 0 <= age <= 1:
        start = prior[1]
    else:
        start = _times()
        time.sleep(0.04)
    end = _times()
    idle, total = end[0] - start[0], end[1] - start[1]
    busy = round(100 * (total - idle) / total) if total > 0 and 0 <= idle <= total else None
    _sample = (time.monotonic(), end, busy)
    return busy


def _busy(cores):
    if os.name == "nt":
        return _windows_busy()
    if cores and hasattr(os, "getloadavg"):
        return min(100, round(100 * os.getloadavg()[0] / cores))


def _ram():
    if os.name == "nt":
        import ctypes as ct

        class Memory(ct.Structure):
            _fields_ = [("size", ct.c_uint32), ("load", ct.c_uint32),
                        ("total", ct.c_uint64), ("available", ct.c_uint64),
                        ("rest", ct.c_uint64 * 5)]

        data = Memory()
        data.size = ct.sizeof(data)
        if ct.windll.kernel32.GlobalMemoryStatusEx(ct.byref(data)):
            return data.available // MIB
    elif sys.platform.startswith("linux"):
        with open("/proc/meminfo", encoding="ascii") as info:
            for line in info:
                if line.startswith("MemAvailable:"):
                    _, size, unit = line.split()
                    if unit == "kB":
                        return int(size) // 1024
    elif sys.platform == "darwin":
        import ctypes as ct
        api = ct.CDLL("/usr/lib/libSystem.B.dylib")
        api.sysctlbyname.argtypes = (ct.c_char_p, ct.c_void_p, ct.POINTER(ct.c_size_t),
                                     ct.c_void_p, ct.c_size_t)

        def query(name, kind=ct.c_uint32):
            value = kind()
            size = ct.c_size_t(ct.sizeof(value))
            if api.sysctlbyname(name, ct.byref(value), ct.byref(size), None, 0) == 0:
                if size.value != ct.sizeof(value):
                    raise ValueError("Unexpected sysctl value size")
                return value.value

        total = query(b"hw.memsize", ct.c_uint64)
        if not total:
            return None
        # XNU already estimates available pages as a whole percentage. Do not
        # count file-backed or purgeable pages again, or assume every cache is free.
        level = query(b"kern.memorystatus_level")
        if level is not None:
            return total * level // (100 * MIB) if level <= 100 else None
        pages = query(b"vm.page_free_count")
        page_size = os.sysconf("SC_PAGE_SIZE")
        if pages is not None and page_size > 0 and pages * page_size <= total:
            return pages * page_size // MIB


def _disk(root):
    # gettempdir() can create a probe file. Keep previews read-only.
    tmp = tempfile.tempdir or next((os.environ[k] for k in ("TMPDIR", "TEMP", "TMP")
                                    if os.environ.get(k)), None)
    if not tmp:
        tmp = Path.home() / "AppData/Local/Temp" if os.name == "nt" else "/tmp"
    return min(shutil.disk_usage(p).free for p in (root, tmp)) // MIB


def _read(probe, *args):
    try:
        value = probe(*args)
        if type(value) is int and value >= 0:
            return value
    except (OSError, AttributeError, ValueError, OverflowError, RuntimeError):
        pass
    return None


class MemoryPressure(ValueError):
    """A measured RAM shortage can clear while queued."""


def _capacity(spec, view, reserved, blocked=None):
    shortage = None
    cores, busy = view["cpu_count"], view["cpu_busy_percent"]
    cpu = max(1, cores * (100 - busy) // 100 - 1) if cores and busy is not None else 1
    limit = min(spec.get("max_workers", LIMIT), cpu) - len(reserved)
    if blocked is not None and limit <= 0:
        blocked.add("cpu")
    for i, key in enumerate(("ram_mib", "disk_mib")):
        field = key + "_per_worker"
        budget, amount = view[key], spec.get(field, DEFAULT[field])
        remaining = budget - sum(pair[i] for pair in reserved) if budget is not None else None
        if blocked is not None and (remaining is None or remaining < amount):
            blocked.add(key.split("_")[0])
        if field in spec:
            if key == "ram_mib" and budget is not None and budget < amount:
                shortage = f"Insufficient ram_mib for one worker ({budget} available, {amount} required)"
            else:
                lanes.require(budget is not None and budget >= amount,
                              "Insufficient or unknown " + key + " for one worker")
        if budget is None or budget < amount:
            limit = min(limit, 1 - len(reserved))
        else:
            limit = min(limit, remaining // amount)
    if shortage:
        raise MemoryPressure(shortage)
    return max(0, limit)


def ready(root, cfg):
    """Estimate capacity without probing locks, writing files or starting adapters."""
    cores = _read(_processors)
    view = dict(cpu_count=cores, cpu_busy_percent=_read(_busy, cores),
                ram_mib=_read(_ram), disk_mib=_read(_disk, root), admission=False)
    view["available_workers"] = _capacity(cfg.get("resources", {}), view, [])
    return view


def preflight(root, cfg):
    """Check write access before any adapter and wait only for known RAM pressure."""
    lanes.runner_state_dir(root, cfg)
    wait = cfg.get("resources", {}).get("wait_seconds", DEFAULT["wait_seconds"])
    deadline = time.monotonic() + wait
    reason = "Resource check exceeded its wait limit"
    while True:
        try:
            view = ready(root, cfg)
            lanes.require(not wait or time.monotonic() < deadline, reason)
            return view
        except MemoryPressure as exc:
            reason = str(exc) + f". Wait limit {wait}s"
        remaining = deadline - time.monotonic()
        lanes.require(remaining > 0, reason)
        time.sleep(min(0.1, remaining))
        lanes.require(time.monotonic() < deadline, reason)


def _claim(stack, folder, name):
    try:
        stack.enter_context(lanes.lock(folder, name, 0))
        return True
    except ValueError:
        # An unsafe lock must never be mistaken for ordinary contention.
        lanes.plain(folder, True)
        lanes.plain(folder / (name + ".lock"))
        return False


def _allocate(stack, folder, root, cfg, wanted, gui, blocked=None):
    # Call under the short allocator lock. A concurrent release can only free capacity.
    if gui and not _claim(stack, folder, "gui"):
        return 0
    available, reserved = [], []
    with ExitStack() as probes:
        for index in range(LIMIT):
            key = "worker-" + str(index)
            lease = probes.enter_context(ExitStack())
            path = folder / (key + ".budget")
            exists = lanes.plain(path)
            if _claim(lease, folder, key):
                available.append((lease, path))
            else:
                lanes.require(exists, "Missing active worker budget")
                with path.open("rb") as source:
                    data = source.read(9)
                lanes.require(len(data) == 8, "Check active worker budget")
                pair = struct.unpack(">II", data)
                lanes.require(all(1 <= n <= 2**30 for n in pair), "Invalid active worker budget")
                reserved.append(pair)
        if not available:
            if blocked is not None:
                blocked.add("cpu")
            return 0
        spec = cfg.get("resources", {})
        view = ready(root, cfg if blocked is None else {})
        count = min(wanted, len(available), _capacity(spec, view, reserved, blocked))
        costs = [spec.get(k, DEFAULT[k]) for k in ("ram_mib_per_worker", "disk_mib_per_worker")]
        for lease, path in available[:count]:
            path.write_bytes(struct.pack(">II", *costs))
            stack.enter_context(lease.pop_all())
        return count


# Fixed-size OS leases for waiters. Unlocked records are stale even after a crash.
WAITERS = 24
AGE_SECONDS = 3
GATES = ("gui", "browser", "io")


def _ticket(folder, stack, start, short, mask):
    for index in range(WAITERS):
        name = "waiting-" + str(index)
        if _claim(stack, folder, name):
            path = folder / (name + ".request")
            lanes.plain(path)
            path.write_bytes(struct.pack(">dBB", start, short, mask))
            return index
    raise ValueError("Worker queue full. Retry after a release")


def _priority(start, short, index):
    # Bounded head start. A short job arriving more than AGE_SECONDS later cannot overtake.
    return (start - AGE_SECONDS * short, start, index)


def _blocked(folder, mask):
    with ExitStack() as probes:
        return any(mask & (1 << i) and not _claim(probes, folder, key)
                   for i, key in enumerate(GATES))


def _ahead(folder, index, priority):
    for pos in range(WAITERS):
        name = "waiting-" + str(pos)
        if pos == index or not lanes.plain(folder / (name + ".lock")):
            continue
        with ExitStack() as probe:
            if _claim(probe, folder, name):
                continue
        path = folder / (name + ".request")
        lanes.require(lanes.plain(path), "Missing live request")
        with path.open("rb") as stream:
            data = stream.read(11)
        lanes.require(len(data) == 10, "Invalid worker request")
        start, short, mask = struct.unpack(">dBB", data)
        lanes.require(float("-inf") < start < float("inf") and short <= 1 and mask < 8,
                      "Invalid worker request")
        if _priority(start, short, pos) < priority and not _blocked(folder, mask):
            return True
    return False


def _shape(spec, name):
    mask = sum(1 << i for i, k in enumerate(GATES) if name in spec.get(k, []))
    return mask, name in spec.get("short", [])


def order(cfg, names, root=None):
    """Only independent isolated units may change order. Prefer ready, short work."""
    spec = cfg.get("resources", {})
    if len(names) < 2 or not any(spec.get(k) for k in (*GATES, "short")):
        return names
    folder = lanes.runner_state_dir(root, cfg)

    def rank(name):
        mask, short = _shape(spec, name)
        return (bool(mask and _blocked(folder, mask)), not short)
    return sorted(names, key=rank)


@contextmanager
def slots(root, cfg, names, *, blocked=None):
    """Lease a compatible prefix without holding resources while queued."""
    lanes.require(names, "Empty adapter batch")
    spec = cfg.get("resources", {})
    mask, short = _shape(spec, names[0])
    request = _request(spec, names[0])
    if spec.get("estimates"):
        cfg = dict(cfg, resources=_for_adapter(spec, names[0]))
    wanted = 1 if mask else next((i for i, n in enumerate(names)
                                 if _request(spec, n) != request), len(names))
    folder = lanes.runner_state_dir(root, cfg)
    start = time.monotonic()
    wait = spec.get("wait_seconds", DEFAULT["wait_seconds"])
    deadline = start + wait
    delay = 0.015
    contention = "Worker capacity busy. Resume after the active run"
    busy = contention
    with ExitStack() as ticket:
        index = None
        while True:
            with ExitStack() as held:
                with lanes.lock(folder, "allocator", max(0, deadline - time.monotonic())):
                    worker.ensure_pool(folder, max(0, deadline - time.monotonic()))
                    worker.ensure_clear(root)
                    lanes.require(not wait or time.monotonic() < deadline, busy)
                    previous, busy = busy, contention
                    if index is None:
                        index = _ticket(folder, ticket, start, short, mask)
                    count = 0
                    if not _ahead(folder, index, _priority(start, short, index)):
                        for i, key in enumerate(GATES):
                            if mask & (1 << i) and not _claim(held, folder, key):
                                if blocked is not None:
                                    blocked.add(key)
                                break
                        else:
                            try:
                                count = _allocate(held, folder, root, cfg, wanted, False, blocked)
                            except MemoryPressure as exc:
                                # Let smaller requests proceed during a measured shortage.
                                ticket.close()
                                index = None
                                if not wait and blocked is not None:
                                    raise
                                busy = str(exc) + f". Wait limit {wait}s"
                    elif blocked is not None:
                        blocked.add("priority")
                    if count:
                        ticket.close()
                if count:
                    with worker.reserve(folder, root):
                        now = time.monotonic()
                        lanes.require(not wait or now < deadline, previous)
                        yield dict(workers=count, wait_seconds=round(now - start, 3))
                    return
            remaining = deadline - time.monotonic()
            lanes.require(remaining > 0, busy)
            time.sleep(min(delay, remaining))
            delay = min(0.05 if short else 0.1, 2 * delay)
