"""Work shared out over processes that share this one's memory (spec: v2/docs/specs/three-viewer.md rule 15).

On Linux a process can be split: its children read the whole city's scene where it lies, and none loads it again. macOS
cannot do that safely, so there each worker loads the scene for itself (the callers' own pools), or the work is done
here, one job after another. The results are the same either way."""
from __future__ import annotations

import gc
import multiprocessing
import os
import sys
import threading
import time
from pathlib import Path

SHARED = os.environ.get("V2_FORK", "1" if sys.platform == "linux" else "0") == "1"
WARM = 0.05                        # the share of a piece of work after which its pace is believed


def memory():
    """(used, allowed) bytes of this machine as it was rented: its container's, not its host's. Files the system keeps
    at hand are not counted. None where that is not told."""
    root = Path("/sys/fs/cgroup")
    for used, most, stat, idle in ((root / "memory.current", root / "memory.max", root / "memory.stat", "inactive_file"),
                                   (root / "memory/memory.usage_in_bytes", root / "memory/memory.limit_in_bytes", root / "memory/memory.stat", "total_inactive_file")):
        try:
            allowed = int(most.read_text())
            kept = dict(line.split() for line in stat.read_text().splitlines())
            return (int(used.read_text()) - int(kept.get(idle, 0)), allowed) if allowed < 1 << 50 else None
        except (OSError, ValueError):                                 # ("max": no limit)
            continue
    return None


def _own():
    """The bytes this process holds alone."""
    return sum(int(line.split()[1]) for line in open("/proc/self/smaps_rollup") if line.startswith("Private_Dirty")) * 1024


def _tried(job):
    """The most it held at any moment, looked at twenty times a second: a grid's making can take ten times the grid."""
    fn, jobs = job
    most, over = [0], threading.Event()

    def look():
        while not over.wait(0.05):
            most[0] = max(most[0], _own())
    t = threading.Thread(target=look, daemon=True)
    t.start()
    for j in jobs:
        fn(j)
    over.set()
    t.join()
    return max(most[0], _own())


def room(fn, jobs, workers, tries=24, share=0.8, grows=1.5, log=print):
    """How many workers the memory holds: one does `tries` jobs from all over, and what it came to hold alone is
    measured. It `grows` with more jobs, as a worker copies each page of the shared scene that it counts on."""
    got = memory()
    if not SHARED or workers < 2 or got is None or len(jobs) < 2:
        return workers
    some = jobs[::max(1, len(jobs) // tries)][:tries]
    with multiprocessing.get_context("fork").Pool(1) as p:
        each = p.apply(_tried, ((fn, some),)) * grows
    used, allowed = memory()
    n = max(1, min(workers, int((allowed * share - used) / max(each, 1))))
    log(f"memory: {used / 1e9:.1f} of {allowed / 1e9:.0f} GB used, {each / 1e9:.2f} GB a worker: {n} workers")
    return n


def lasting(fn, jobs, workers, chunk=1, log=print):
    """together(), for work that keeps each job's result on disk: when the system ends a worker (its memory is full),
    half as many go on from the first job not yet handed back."""
    from concurrent.futures.process import BrokenProcessPool
    done = 0
    while True:
        try:
            for r in together(fn, jobs[done:], workers, chunk):
                yield r
                done += 1
            return
        except BrokenProcessPool:
            if workers < 2:
                raise
            workers //= 2
            log(f"a worker was ended by the system after {done} of {len(jobs)}: on with {workers}")


def together(fn, jobs, workers, chunk=1):
    """fn of each job, in order. `fn` is a module's own function and finds what it needs in the module."""
    if not SHARED or workers < 2 or len(jobs) < 2:
        yield from map(fn, jobs)
        return
    from concurrent.futures import ProcessPoolExecutor
    gc.collect()
    gc.freeze()                    # (a collection in a child would copy every page it looks at)
    try:
        with ProcessPoolExecutor(max_workers=workers, mp_context=multiprocessing.get_context("fork")) as ex:
            yield from ex.map(fn, jobs, chunksize=chunk)
    finally:
        gc.unfreeze()


class Pace:
    """Stops the run when a piece of work would not be done in time (V2_STOP_AT, seconds since 1970): a rented machine
    is paid by the hour. `leave`: the share of the time left that what comes after needs."""

    def __init__(self, what, total, leave=0.0, clock=time.time):
        self.what, self.total, self.leave, self.clock = what, total, leave, clock
        self.stop, self.t0 = float(os.environ.get("V2_STOP_AT", 0)), clock()

    def at(self, done):
        """The seconds still to go, by the pace so far; None while it is too early to say."""
        if done < max(1, self.total * WARM):
            return None
        now = self.clock()
        left = (now - self.t0) / done * (self.total - done)
        if self.stop and now + left > self.stop - self.leave * (self.stop - now):
            raise SystemExit(f"{self.what}: {left / 60:.0f} minutes to go, {(self.stop - now) / 60:.0f} left: stopped, over the approved time")
        return left
