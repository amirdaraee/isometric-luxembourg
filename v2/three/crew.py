"""Work shared out over processes that share this one's memory (spec: v2/docs/specs/three-viewer.md rule 15).

On Linux a process can be split: its children read the whole city's scene where it lies, and none loads it again. macOS
cannot do that safely, so there each worker loads the scene for itself (the callers' own pools), or the work is done
here, one job after another. The results are the same either way."""
from __future__ import annotations

import gc
import multiprocessing
import os
import sys
import time

SHARED = os.environ.get("V2_FORK", "1" if sys.platform == "linux" else "0") == "1"
WARM = 0.05                        # the share of a piece of work after which its pace is believed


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
