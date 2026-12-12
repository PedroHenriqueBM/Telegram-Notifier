"""Detect RAM, GPU memory and free disk on Linux and Windows."""
from __future__ import annotations

import ctypes
import os
import shutil
import subprocess
import sys
from pathlib import Path

from ..domain.recommendation import Hardware

_GIB = 1024 ** 3


def _ram_gb() -> float:
    try:
        if sys.platform == "win32":
            class MemoryStatus(ctypes.Structure):
                _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong)] + [
                    (n, ctypes.c_ulonglong) for n in ("ullTotalPhys", "ullAvailPhys", "ullTotalPageFile",
                                                      "ullAvailPageFile", "ullTotalVirtual",
                                                      "ullAvailVirtual", "ullAvailExtendedVirtual")]
            status = MemoryStatus()
            status.dwLength = ctypes.sizeof(status)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status))
            return status.ullTotalPhys / _GIB
        return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") / _GIB
    except (OSError, ValueError, AttributeError):
        return 0.0


def _vram_gb() -> float:
    exe = shutil.which("nvidia-smi")
    if not exe:
        return 0.0
    try:
        out = subprocess.run([exe, "--query-gpu=memory.total", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=10,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
        return max((int(x) for x in out.split() if x.isdigit()), default=0) / 1024
    except (OSError, subprocess.SubprocessError):
        return 0.0


def detect() -> Hardware:
    try:
        free = shutil.disk_usage(Path.home()).free / _GIB
    except OSError:
        free = 0.0
    return Hardware(_ram_gb(), _vram_gb(), free, os.cpu_count() or 1)
