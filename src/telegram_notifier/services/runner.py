"""Background orchestration: periodic log checks and scheduled project reports."""
from __future__ import annotations

import threading
import time
from typing import Callable

from ..domain.errors import NotifierError, OllamaError
from ..domain.models import AppState, Item
from ..infrastructure.ollama_client import OllamaClient
from ..infrastructure.telegram_client import TelegramClient
from .analysis_service import AnalysisService, ProjectResult
from .events import Event, EventKind
from .notification_service import NotificationService, format_findings

EventSink = Callable[[Event], None]
MAX_BACKOFF_SECONDS = 1800


class MonitorRunner:
    """Owns one scheduler thread. Settings are re-read at every start()."""

    def __init__(self, state: AppState, sink: EventSink) -> None:
        self.state = state
        self.sink = sink
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._busy: set[str] = set()
        self._cancelled: set[str] = set()
        self._fails: dict[str, int] = {}
        self._last_done: dict[str, float] = {}
        self._lock = threading.Lock()
        self._next_log: dict[str, float] = {}
        self._next_report: dict[str, float] = {}
        self._analysis: AnalysisService | None = None
        self._notifier: NotificationService | None = None
        self.effective_context: int = state.settings.context_tokens

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive() and not self._stop.is_set()

    # ---- model validation ---------------------------------------------------------
    def preflight(self) -> int:
        """Check that the model loads with the configured context. Raises OllamaError.

        Returns the context actually used (never above what the model supports)."""
        s = self.state.settings
        model_max = OllamaClient(s.ollama_url, s.ollama_model, s.context_tokens).preflight()
        self.effective_context = min(s.context_tokens, model_max) if model_max else s.context_tokens
        return self.effective_context

    # ---- lifecycle ------------------------------------------------------------
    def start(self) -> None:
        if self._thread is not None and self._stop.is_set():
            self._thread.join(timeout=3)   # previous stop() may still be winding down
        if self.running:
            return
        self._build_services()
        self._stop.clear()
        self._fails.clear()
        now = time.monotonic()
        self._next_log = {i.id: now for i in self.state.items}
        self._next_report = {i.id: now + (i.report_frequency_minutes or 0) * 60
                             for i in self.state.items}
        self._thread = threading.Thread(target=self._loop, name="monitor", daemon=True)
        self._thread.start()
        self.sink(Event(EventKind.INFO, message="ev.started"))

    def stop(self) -> None:
        self._stop.set()
        with self._lock:
            self._cancelled |= set(self._busy)     # abort running scheduled jobs
        self.sink(Event(EventKind.INFO, message="ev.stopped"))

    def cancel(self, item: Item) -> None:
        with self._lock:
            self._cancelled |= {k for k in self._busy if k.startswith(item.id + ":")}

    def is_busy(self, item: Item) -> bool:
        return any(k.startswith(item.id + ":") for k in self._busy)

    def _build_services(self) -> None:
        s = self.state.settings
        ctx = self.effective_context or s.context_tokens
        self._analysis = AnalysisService(OllamaClient(s.ollama_url, s.ollama_model, ctx), ctx)
        self._notifier = NotificationService(TelegramClient(s.bot_token))

    # ---- scheduler ------------------------------------------------------------
    def _loop(self) -> None:
        while not self._stop.is_set():
            now = time.monotonic()
            for item in list(self.state.items):
                if not item.enabled:
                    continue
                if item.monitors_logs and now >= self._next_log.get(item.id, 0):
                    self._spawn(item, "log", self._check_logs)
                if item.has_scheduled_report and now >= self._next_report.setdefault(
                        item.id, now + self._interval(item, "static")):
                    self._spawn(item, "static", self._run_report)
            self._stop.wait(1.0)

    def _spawn(self, item: Item, kind: str, fn: Callable[[Item], None]) -> bool:
        key = f"{item.id}:{kind}"
        with self._lock:
            if key in self._busy:      # never overlap jobs of the same kind
                return False
            self._busy.add(key)
            self._cancelled.discard(key)

        def job() -> None:
            self.sink(Event(EventKind.BUSY, item.name, busy=True, job=kind))
            try:
                fn(item)
                self._fails.pop(key, None)
                # the interval is the pause BETWEEN runs: it starts when this one ends
                table = self._next_report if kind == "static" else self._next_log
                table[item.id] = time.monotonic() + self._interval(item, kind)
            except Exception as exc:  # noqa: BLE001 - background thread must never die silently
                self._on_failure(item, kind, key, exc)
            finally:
                self._last_done[key] = time.monotonic()
                with self._lock:
                    self._busy.discard(key)
                self.sink(Event(EventKind.BUSY, item.name, busy=False, job=kind))
        threading.Thread(target=job, daemon=True).start()
        return True

    def _interval(self, item: Item, kind: str) -> float:
        if kind == "static":
            return (item.report_frequency_minutes or 1) * 60
        return self.state.settings.poll_interval_seconds

    def schedule(self, item: Item) -> list[tuple[str, bool, float | None, float | None]]:
        """Per scheduled job: (kind, running now, seconds until next run, seconds since last run)."""
        now = time.monotonic()
        out = []
        for kind, active, table in (("log", item.monitors_logs, self._next_log),
                                    ("static", item.has_scheduled_report, self._next_report)):
            key = f"{item.id}:{kind}"
            busy = key in self._busy
            if not (active or busy):
                continue
            due = table.get(item.id)
            wait = max(0.0, due - now) if self.running and item.enabled and due is not None else None
            last = now - self._last_done[key] if key in self._last_done else None
            out.append((kind, busy, wait, last))
        return out

    def _rearm(self, item: Item, kind: str) -> None:
        """The interval counts from the END of a run, so runs never pile up."""
        if kind == "log":
            self._next_log[item.id] = time.monotonic() + self.state.settings.poll_interval_seconds
        elif item.report_frequency_minutes:
            self._next_report[item.id] = time.monotonic() + item.report_frequency_minutes * 60

    def _on_failure(self, item: Item, kind: str, key: str, exc: Exception) -> None:
        code = exc.code if isinstance(exc, OllamaError) else ""
        text = str(exc) if isinstance(exc, NotifierError) else repr(exc)
        # Exponential back-off so a broken model/server is not hammered (and the log is not flooded).
        n = self._fails[key] = self._fails.get(key, 0) + 1
        base = self._interval(item, kind)
        wait = min(base * (2 ** n), MAX_BACKOFF_SECONDS)
        table = self._next_report if kind == "static" else self._next_log
        table[item.id] = time.monotonic() + wait
        self.sink(Event(EventKind.ERROR, item.name, "ev.job_failed",
                        {"error": text, "code": code, "wait": int(wait)}, job=kind))

    # ---- jobs -----------------------------------------------------------------
    def _progress(self, item: Item, kind: str):
        def emit(done: int, total: int, label: str) -> None:
            self.sink(Event(EventKind.PROGRESS, item.name,
                            args={"done": done, "total": total, "label": label}, job=kind))
        return emit

    def _check_logs(self, item: Item) -> None:
        assert self._analysis and self._notifier
        self._progress(item, "log")(0, 0, "")           # indeterminate: one LLM call
        findings = self._analysis.analyze_logs(item)
        if findings is None:
            return
        self.sink(Event(EventKind.INFO, item.name, "ev.logs_checked", {"n": len(findings)}))
        if findings:
            self.sink(Event(EventKind.FINDINGS, item.name, findings=findings))
            self._deliver(item, format_findings(f"🚨 {item.name} — logs", findings))

    def _run_report(self, item: Item) -> None:
        assert self._analysis and self._notifier
        key = f"{item.id}:static"
        self.sink(Event(EventKind.INFO, item.name, "ev.report_started"))
        result = self._analysis.analyze_project(
            item, progress=self._progress(item, "static"),
            cancelled=lambda: key in self._cancelled)
        self.sink(Event(EventKind.FINDINGS, item.name, findings=result.findings))
        if result.cancelled:
            self.sink(Event(EventKind.INFO, item.name, "ev.report_cancelled"))
            return
        self.sink(Event(EventKind.INFO, item.name, "ev.report_done", {
            "n": len(result.findings), "files": result.files, "parts": result.parts}))
        if result.skipped or result.failed:
            self.sink(Event(EventKind.INFO, item.name, "ev.coverage_gaps", {
                "skipped": len(result.skipped), "failed": len(result.failed)}))
        self._deliver(item, self._report_text(item, result))

    @staticmethod
    def _report_text(item: Item, r: ProjectResult) -> str:
        title = f"📋 {item.name} — project report"
        body = format_findings(title, r.findings) if r.findings else f"{title}\n\n✅ No findings."
        cover = f"\n\n🔎 Analyzed {r.files} file(s) in {r.parts} part(s)."
        if r.skipped:
            cover += f" Skipped {len(r.skipped)} (binary/large/lock files)."
        if r.failed:
            cover += f" ⚠️ {len(r.failed)} part(s) could not be processed by the model."
        return body + cover

    def run_report_now(self, item: Item) -> bool:
        """Manual trigger from the UI. Works even when the scheduler is stopped."""
        if not item.can_analyze_project:
            return False
        if self._analysis is None or not self.running:
            self._build_services()
        return self._spawn(item, "static", self._run_report)

    def _deliver(self, item: Item, text: str) -> None:
        assert self._notifier
        err = self._notifier.notify(item, text)
        if err:
            self.sink(Event(EventKind.ERROR, item.name, "ev.telegram_failed",
                            {"error": f"{item.telegram_chat}: {err}", "tg_code": err.code}))
        else:
            self.sink(Event(EventKind.NOTIFIED, item.name, "ev.notified"))
