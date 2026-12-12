"""Writes crashes (including segfaults) to ``crash.log`` so they can be diagnosed."""
from __future__ import annotations

import faulthandler
import sys
import threading
import time
import traceback
from pathlib import Path

_handle = None


def install(directory: Path) -> Path | None:
    global _handle
    try:
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / "crash.log"
        if path.exists() and path.stat().st_size > 1_000_000:
            path.unlink()
        _handle = path.open("a", encoding="utf-8")
    except OSError:
        return None
    faulthandler.enable(file=_handle, all_threads=True)

    def record(exc_type, exc, tb) -> None:
        _handle.write(f"\n--- {time.strftime('%Y-%m-%d %H:%M:%S')} ---\n")
        traceback.print_exception(exc_type, exc, tb, file=_handle)
        _handle.flush()
        if sys.stderr:
            traceback.print_exception(exc_type, exc, tb)

    sys.excepthook = record
    threading.excepthook = lambda a: record(a.exc_type, a.exc_value, a.exc_traceback)
    return path
