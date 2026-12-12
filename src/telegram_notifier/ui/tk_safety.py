"""Keeps the garbage collector on the Tk (main) thread.

Tk is not thread-safe. Python's automatic GC runs in *whichever* thread happens to allocate,
so a background job could finalize dead Tk objects (fonts, variables, images) from the wrong
thread and crash the whole process with a segmentation fault. We turn automatic GC off and
collect periodically from the Tk event loop instead.
"""
from __future__ import annotations

import gc

INTERVAL_MS = 2000
FULL_EVERY = 15          # one full collection every FULL_EVERY ticks


def install(root) -> None:
    gc.disable()
    tick = 0

    def collect() -> None:
        nonlocal tick
        tick += 1
        gc.collect() if tick % FULL_EVERY == 0 else gc.collect(1)
        root.after(INTERVAL_MS, collect)

    root.after(INTERVAL_MS, collect)
