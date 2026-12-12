"""Use-cases that ask the LLM to analyse logs and source code.

Coverage guarantee: *every* text file is analysed. Content that does not fit the model
context is split; if the model still reports an overflow, the piece is halved and retried.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from typing import Callable

from ..domain.errors import ContextOverflowError, OllamaError
from ..domain.models import Finding, Item, Severity
from ..infrastructure.file_system import (
    MIN_CHUNK_CHARS, char_budget, read_log_snapshot, scan_project, split_text,
)
from ..infrastructure.ollama_client import LLMClient

_FORMAT = (
    'Answer ONLY with JSON: {"findings":[{"location":"file or component",'
    '"severity":"info|low|medium|high|critical","title":"short title",'
    '"description":"what is wrong and why it matters",'
    '"recommendation":"how to fix it"}]}. Use {"findings":[]} when nothing matches the rules. '
    "Do not invent problems that are not in the provided content."
)

LOG_SYSTEM = (
    "You are a log monitoring assistant. Check the log excerpt against the user's rules "
    "and report only real occurrences. " + _FORMAT
)
STATIC_SYSTEM = (
    "You are a secure code reviewer doing static analysis of one file (or one part of it). "
    "Check the code against the user's rules. " + _FORMAT
)

# progress(done, total, label)
ProgressFn = Callable[[int, int, str], None]


def _to_findings(data: dict, source: str, default_location: str) -> list[Finding]:
    out: list[Finding] = []
    for raw in data.get("findings", []) or []:
        # tiny models sometimes echo the answer template back; that is not a finding
        if not isinstance(raw, dict) or not raw.get("title") or raw.get("title") == "short title":
            continue
        out.append(Finding(
            source=source,
            location=str(raw.get("location") or default_location),
            severity=Severity.parse(raw.get("severity")),
            title=str(raw["title"]),
            description=str(raw.get("description", "")),
            recommendation=str(raw.get("recommendation", "")),
        ))
    return out


@dataclass
class ProjectResult:
    findings: list[Finding] = field(default_factory=list)
    files: int = 0
    parts: int = 0                       # LLM calls that completed
    skipped: list[tuple[str, str]] = field(default_factory=list)
    failed: list[str] = field(default_factory=list)   # parts the model could not process
    cancelled: bool = False


class AnalysisService:
    def __init__(self, llm: LLMClient, context_tokens: int) -> None:
        self.llm = llm
        self.budget = char_budget(context_tokens)
        self._last_log_signature: dict[str, tuple] = {}

    # ---- logs ---------------------------------------------------------------
    def analyze_logs(self, item: Item) -> list[Finding] | None:
        """Returns None when nothing changed since the last check (saves LLM calls)."""
        budget = self.budget
        while True:
            snap = read_log_snapshot(item.log_folder, budget)
            if snap is None or not snap.text.strip():
                return None
            if self._last_log_signature.get(item.id) == snap.signature and budget == self.budget:
                return None
            user = f"RULES:\n{item.log_rules}\n\nLATEST LOG LINES:\n{snap.text}"
            try:
                data = self.llm.ask_json(LOG_SYSTEM, user)
            except ContextOverflowError:
                if budget <= MIN_CHUNK_CHARS:
                    raise
                budget //= 2          # keep only the most recent half and retry
                continue
            self._last_log_signature[item.id] = snap.signature
            return _to_findings(data, "log", item.log_folder)

    # ---- project ------------------------------------------------------------
    def analyze_project(self, item: Item, progress: ProgressFn | None = None,
                        cancelled: Callable[[], bool] = lambda: False) -> ProjectResult:
        scan = scan_project(item.project_folder)
        result = ProjectResult(files=len(scan.files), skipped=scan.skipped)

        # Plan everything up-front so progress has a real denominator.
        queue: deque[tuple[str, int, int, str]] = deque()
        import os
        for path in scan.files:
            try:
                text = path.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            pieces = split_text(text, self.budget) if text.strip() else []
            rel = os.path.relpath(path, item.project_folder)
            for i, piece in enumerate(pieces, 1):
                queue.append((rel, i, len(pieces), piece))
        total = len(queue)
        done = 0
        if progress:
            progress(0, total, "")

        while queue:
            if cancelled():
                result.cancelled = True
                break
            rel, idx, n, text = queue.popleft()
            if len(text) > self.budget:      # budget shrank after an overflow: pre-split, don't waste a call
                parts = split_text(text, self.budget)
                for h in reversed(parts):
                    queue.appendleft((rel, idx, n, h))
                total += len(parts) - 1
                continue
            label = f"{rel} ({idx}/{n})"
            user = (f"RULES:\n{item.static_rules}\n\nFILE: {rel} (part {idx} of {n})\n"
                    f"```\n{text}\n```")
            try:
                data = self._ask_with_retry(STATIC_SYSTEM, user)
            except ContextOverflowError:
                if len(text) <= MIN_CHUNK_CHARS:
                    result.failed.append(label)
                else:                                   # halve and retry both halves first
                    self.budget = max(MIN_CHUNK_CHARS, len(text) // 2)   # learn the real chars/token ratio
                    halves = split_text(text, len(text) // 2 + 1)
                    for h in reversed(halves):
                        queue.appendleft((rel, idx, n, h))
                    total += len(halves) - 1
                    if progress:
                        progress(done, total, label)
                continue
            except OllamaError as exc:
                if exc.code != "bad_json":
                    raise                               # unreachable / memory / model missing: abort job
                result.failed.append(label)
                data = {}
            result.findings += _to_findings(data, "static", rel)
            result.parts += 1
            done += 1
            if progress:
                progress(done, total, label)
        return result

    def _ask_with_retry(self, system: str, user: str) -> dict:
        try:
            return self.llm.ask_json(system, user)
        except OllamaError as exc:
            if exc.code != "bad_json":
                raise
            return self.llm.ask_json(system, user)     # one retry for malformed JSON
