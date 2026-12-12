"""Install Ollama (no administrator rights), start its server and pull a model.

Downloads come from Ollama's official GitHub releases and are checked against the
SHA-256 list published with them.
"""
from __future__ import annotations

import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import tarfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Callable

from ..domain.errors import OllamaError
from .http import HttpError, request_json

RELEASE_URL = "https://github.com/ollama/ollama/releases/latest/download/"
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}
RUNTIME_DISK_GB = 8.0          # installer/archive + unpacked libraries

Progress = Callable[[str, int, int], None]   # (stage, done, total); total 0 = unknown
Cancelled = Callable[[], bool]


def is_local(url: str) -> bool:
    return (urllib.parse.urlparse(url).hostname or "") in LOCAL_HOSTS


def data_dir() -> Path:
    if sys.platform == "win32":
        return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData/Local") / "telegram-notifier"
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "telegram-notifier"


def find_binary() -> Path | None:
    if found := shutil.which("ollama"):
        return Path(found)
    if sys.platform == "win32":
        candidate = data_dir().parent / "Programs" / "Ollama" / "ollama.exe"
    else:
        candidate = data_dir() / "ollama" / "bin" / "ollama"
    return candidate if candidate.is_file() else None


def asset_name() -> str:
    if sys.platform == "win32":
        return "OllamaSetup.exe"
    arch = {"x86_64": "amd64", "amd64": "amd64", "aarch64": "arm64", "arm64": "arm64"}.get(
        platform.machine().lower())
    if not sys.platform.startswith("linux") or not arch:
        raise OllamaError(f"no automatic install for {sys.platform}/{platform.machine()}", "install")
    return f"ollama-linux-{arch}.tar.zst"


def server_up(url: str) -> bool:
    try:
        request_json(f"{url.rstrip('/')}/api/version", timeout=3)
        return True
    except HttpError:
        return False


def _child_env(url: str) -> dict[str, str]:
    env = dict(os.environ)
    # A PyInstaller executable points LD_LIBRARY_PATH at its own libraries: undo it for children.
    original = env.pop("LD_LIBRARY_PATH_ORIG", None)
    if original is not None:
        env["LD_LIBRARY_PATH"] = original
    elif getattr(sys, "frozen", False):
        env.pop("LD_LIBRARY_PATH", None)
    env["OLLAMA_HOST"] = urllib.parse.urlparse(url).netloc
    return env


def ensure_running(url: str, timeout: float = 60) -> None:
    """Start ``ollama serve`` in the background when the local server is not answering."""
    if server_up(url):
        return
    binary = find_binary()
    if not binary:
        raise OllamaError("Ollama is not installed", "unreachable")
    data_dir().mkdir(parents=True, exist_ok=True)
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)   # hidden console, shared by its child runners
    with open(data_dir() / "ollama-serve.log", "ab") as log:
        subprocess.Popen([str(binary), "serve"], stdout=log, stderr=log, stdin=subprocess.DEVNULL,
                         env=_child_env(url), creationflags=flags, start_new_session=os.name != "nt")
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if server_up(url):
            return
        time.sleep(0.5)
    raise OllamaError("Ollama was installed but its server did not start", "install")


def expected_sha256(listing: str, name: str) -> str:
    for line in listing.splitlines():
        parts = line.split()
        if len(parts) == 2 and parts[1].lstrip("*").removeprefix("./") == name:
            return parts[0].lower()
    raise OllamaError(f"{name} is not in the checksum list", "install")


def download(name: str, target: Path, progress: Progress, cancelled: Cancelled) -> None:
    with urllib.request.urlopen(RELEASE_URL + "sha256sum.txt", timeout=60) as resp:  # nosec - fixed URL
        wanted = expected_sha256(resp.read().decode(), name)
    digest, done = hashlib.sha256(), 0
    with urllib.request.urlopen(RELEASE_URL + name, timeout=60) as resp, open(target, "wb") as out:  # nosec
        total = int(resp.headers.get("Content-Length") or 0)
        while chunk := resp.read(1 << 20):
            if cancelled():
                raise OllamaError("cancelled", "cancelled")
            out.write(chunk)
            digest.update(chunk)
            done += len(chunk)
            progress("download", done, total)
    if digest.hexdigest() != wanted:
        raise OllamaError("the downloaded file is corrupted (checksum mismatch)", "install")


def extract_tar_zst(archive: Path, destination: Path) -> None:
    import zstandard
    destination.mkdir(parents=True, exist_ok=True)
    with open(archive, "rb") as raw, zstandard.ZstdDecompressor().stream_reader(raw) as stream:
        with tarfile.open(fileobj=stream, mode="r|") as tar:
            if hasattr(tarfile, "data_filter"):
                tar.extractall(destination, filter="data")
            else:                       # old Python: official, checksum-verified archive
                tar.extractall(destination)


def install(progress: Progress, cancelled: Cancelled = lambda: False) -> None:
    name = asset_name()
    work = data_dir() / "download"
    work.mkdir(parents=True, exist_ok=True)
    package = work / name
    try:
        download(name, package, progress, cancelled)
        progress("install", 0, 0)
        if sys.platform == "win32":
            code = subprocess.run([str(package), "/VERYSILENT", "/NORESTART", "/SUPPRESSMSGBOXES"],
                                  timeout=1800).returncode
            if code:
                raise OllamaError(f"the Ollama installer exited with code {code}", "install")
        else:
            staging, final = data_dir() / "ollama.new", data_dir() / "ollama"
            shutil.rmtree(staging, ignore_errors=True)
            extract_tar_zst(package, staging)
            shutil.rmtree(final, ignore_errors=True)
            staging.rename(final)       # never leave a half-extracted install behind
    except (urllib.error.URLError, OSError, subprocess.SubprocessError, tarfile.TarError) as exc:
        raise OllamaError(str(getattr(exc, "reason", exc)), "install") from exc
    finally:
        shutil.rmtree(work, ignore_errors=True)
    if not find_binary():
        raise OllamaError("Ollama was not found after installing", "install")


def pull_model(url: str, model: str, progress: Progress, cancelled: Cancelled = lambda: False) -> None:
    req = urllib.request.Request(f"{url.rstrip('/')}/api/pull", method="POST",
                                 data=json.dumps({"model": model}).encode(),
                                 headers={"Content-Type": "application/json"})
    last = ""
    try:
        with urllib.request.urlopen(req, timeout=300) as resp:  # nosec - local server
            for line in resp:
                if cancelled():
                    raise OllamaError("cancelled", "cancelled")
                event = json.loads(line)
                if event.get("error"):
                    raise OllamaError(event["error"], "install")
                last = event.get("status", "")
                progress("model", int(event.get("completed") or 0), int(event.get("total") or 0))
    except (urllib.error.URLError, OSError, ValueError) as exc:
        raise OllamaError(str(getattr(exc, "reason", exc)), "install") from exc
    if last != "success":
        raise OllamaError(f"model download ended early ({last})", "install")
