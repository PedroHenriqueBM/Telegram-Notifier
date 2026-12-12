"""Filesystem access: log tailing and project file discovery/chunking."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

CHARS_PER_TOKEN = 3          # conservative estimate (code/logs tokenize poorly)
PROMPT_RESERVE = 0.35        # share of the context kept for rules + answer

LOG_EXTENSIONS = {".log", ".txt", ".out", ".err", ""}
# Everything that is text gets analysed. Only noise/binary/huge files are skipped (and reported).
SKIP_NAMES = {"package-lock.json", "yarn.lock", "pnpm-lock.yaml", "poetry.lock", "Cargo.lock",
              "composer.lock", "Pipfile.lock"}
SKIP_SUFFIXES = {".min.js", ".min.css", ".map", ".svg", ".lock"}
SKIP_DIRS = {".git", "node_modules", "venv", ".venv", "__pycache__", "dist", "build",
             ".idea", ".vscode", "target", ".mypy_cache", ".pytest_cache"}
MAX_FILE_BYTES = 1_000_000
MIN_CHUNK_CHARS = 400


def char_budget(context_tokens: int) -> int:
    """How many characters of *content* fit in the model context."""
    return max(500, int(context_tokens * CHARS_PER_TOKEN * (1 - PROMPT_RESERVE)))


@dataclass(frozen=True)
class LogSnapshot:
    signature: tuple          # changes whenever any log file changes
    text: str                 # most recent lines that fit the budget, labelled per file
    files: int


def read_log_snapshot(folder: str, budget: int) -> LogSnapshot | None:
    """Collect the *latest* log lines that fit in ``budget`` characters."""
    root = Path(folder)
    if not root.is_dir():
        return None
    files = []
    for p in root.rglob("*"):
        if p.is_file() and p.suffix.lower() in LOG_EXTENSIONS:
            try:
                st = p.stat()
            except OSError:
                continue
            files.append((st.st_mtime, st.st_size, p))
    files.sort(key=lambda t: t[0], reverse=True)
    signature = tuple((str(p), size, int(m)) for m, size, p in files)
    remaining = budget
    parts: list[str] = []
    used = 0
    for _, _, p in files:
        if remaining <= 200:
            break
        tail = _tail(p, remaining)
        if tail:
            parts.append(f"### {p.name}\n{tail}")
            remaining -= len(tail) + len(p.name) + 6
            used += 1
    parts.reverse()
    return LogSnapshot(signature, "\n".join(parts), used)


def _tail(path: Path, max_chars: int) -> str:
    try:
        size = path.stat().st_size
        with path.open("rb") as fh:
            fh.seek(max(0, size - max_chars * 4))  # UTF-8: up to 4 bytes per char
            raw = fh.read()
    except OSError:
        return ""
    text = raw.decode("utf-8", "replace")[-max_chars:]
    if size > len(raw) or len(text) == max_chars:
        text = text.split("\n", 1)[-1] if "\n" in text else text  # drop partial first line
    return text.strip("\n")


@dataclass(frozen=True)
class CodeChunk:
    path: str          # relative path
    index: int
    total: int
    text: str


@dataclass
class ProjectScan:
    files: list[Path]
    skipped: list[tuple[str, str]]     # (relative path, reason: binary|large|noise)


def _is_binary(path: Path) -> bool:
    try:
        with path.open("rb") as fh:
            return b"\x00" in fh.read(2048)
    except OSError:
        return True


def scan_project(folder: str) -> ProjectScan:
    root = Path(folder)
    files: list[Path] = []
    skipped: list[tuple[str, str]] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        for name in sorted(filenames):
            p = Path(dirpath) / name
            rel = os.path.relpath(p, root)
            low = name.lower()
            if name in SKIP_NAMES or any(low.endswith(suf) for suf in SKIP_SUFFIXES):
                skipped.append((rel, "noise"))
                continue
            try:
                size = p.stat().st_size
            except OSError:
                continue
            if size == 0:
                continue
            if size > MAX_FILE_BYTES:
                skipped.append((rel, "large"))
            elif _is_binary(p):
                skipped.append((rel, "binary"))
            else:
                files.append(p)
    return ProjectScan(files, skipped)


def split_text(text: str, budget: int) -> list[str]:
    """Split on line boundaries into pieces of at most ``budget`` characters."""
    pieces: list[str] = []
    current: list[str] = []
    size = 0
    for line in text.splitlines(keepends=True):
        while len(line) > budget:                 # pathological very long line
            if current:
                pieces.append("".join(current)); current, size = [], 0
            pieces.append(line[:budget]); line = line[budget:]
        if size + len(line) > budget and current:
            pieces.append("".join(current)); current, size = [], 0
        current.append(line); size += len(line)
    if current:
        pieces.append("".join(current))
    return pieces


def chunk_file(root: str, path: Path, budget: int) -> list[CodeChunk]:
    """Split one file into pieces that each fit the model context (line-aligned)."""
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    if not text.strip():
        return []
    pieces = split_text(text, budget)
    rel = os.path.relpath(path, root)
    return [CodeChunk(rel, i + 1, len(pieces), t) for i, t in enumerate(pieces)]
