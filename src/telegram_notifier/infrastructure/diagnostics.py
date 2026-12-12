"""Crash diagnostics and interpreter safety for a Tk application with worker threads."""
from __future__ import annotations

import faulthandler
import gc
import sys
import threading
import time
import traceback
from pathlib import Path

_log_file = None


def install(directory: Path) -> Path:
    """Write native crashes (segfault) and unhandled errors to ``crash.log``."""
    global _log_file
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "crash.log"
    _log_file = open(path, "a", encoding="utf-8", buffering=1)  # noqa: SIM115 - lives with the process
    _log_file.write(f"\n=== start {time.strftime('%Y-%m-%d %H:%M:%S')} ===\n")
    faulthandler.enable(_log_file, all_threads=True)
    sys.excepthook = lambda t, v, tb: log_exception(t, v, tb)
    threading.excepthook = lambda a: log_exception(a.exc_type, a.exc_value, a.exc_traceback)
    return path


def log_exception(exc_type, value, tb) -> None:
    if _log_file:
        _log_file.write("".join(traceback.format_exception(exc_type, value, tb)))


def main_thread_gc(widget, every_ms: int = 3000) -> None:
    """Tk objects must only be finalised on the UI thread.

    Python's cyclic GC runs on whichever thread happens to allocate, so a worker thread
    could destroy Tk fonts/variables/images and crash the interpreter. Disable the
    automatic collector and run it from the Tk event loop instead.
    """
    gc.disable()

    def collect() -> None:
        gc.collect()
        widget.after(every_ms, collect)

    widget.after(every_ms, collect)
