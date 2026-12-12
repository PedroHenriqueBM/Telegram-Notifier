from telegram_notifier.domain.errors import TelegramError
from telegram_notifier.domain.models import Item, Severity
from telegram_notifier.services.analysis_service import AnalysisService
from telegram_notifier.services.notification_service import NotificationService, format_findings


class FakeLLM:
    def __init__(self):
        self.calls = []

    def ask_json(self, system, user):
        self.calls.append(user)
        return {"findings": [{"location": "f", "severity": "high", "title": "Hardcoded secret",
                              "description": "d", "recommendation": "r"}, {"bad": 1}]}


def test_log_analysis_skips_unchanged_logs(tmp_path):
    (tmp_path / "a.log").write_text("ERROR boom\n")
    item = Item(name="n", telegram_chat="1", log_folder=str(tmp_path), log_rules="errors")
    llm = FakeLLM()
    svc = AnalysisService(llm, 4096)
    first = svc.analyze_logs(item)
    assert len(first) == 1 and first[0].severity is Severity.HIGH
    assert svc.analyze_logs(item) is None and len(llm.calls) == 1


def test_project_analysis_sends_every_chunk(tmp_path):
    (tmp_path / "a.py").write_text("x=1\n" * 3000)
    item = Item(name="n", telegram_chat="1", project_folder=str(tmp_path), static_rules="r")
    llm = FakeLLM()
    out = AnalysisService(llm, 1024).analyze_project(item)
    assert len(llm.calls) > 1 and len(out.findings) == len(llm.calls) == out.parts


def test_notification_sends_to_the_single_recipient():
    sent = []

    class N:
        def send(self, chat, text):
            if chat == "2":
                raise TelegramError("nope")
            sent.append(chat)

    service = NotificationService(N())
    assert service.notify(Item(name="n", telegram_chat="1"), "hi") is None and sent == ["1"]
    assert str(service.notify(Item(name="n", telegram_chat="2"), "hi")) == "nope"


def test_format_orders_by_severity():
    f = AnalysisService(FakeLLM(), 1024)
    from telegram_notifier.domain.models import Finding
    text = format_findings("T", [Finding("log", "a", Severity.LOW, "low one"),
                                 Finding("log", "a", Severity.CRITICAL, "crit one")])
    assert text.index("crit one") < text.index("low one")


def test_overflow_halves_the_piece_and_still_analyses_everything(tmp_path):
    from telegram_notifier.domain.errors import ContextOverflowError

    class Tight(FakeLLM):
        def ask_json(self, system, user):
            if len(user) > 1500:
                raise ContextOverflowError()
            return super().ask_json(system, user)

    (tmp_path / "a.py").write_text("y = 1\n" * 400)       # 2400 chars -> fits budget, overflows model
    item = Item(name="n", telegram_chat="1", project_folder=str(tmp_path), static_rules="r")
    seen = []
    res = AnalysisService(Tight(), 4096).analyze_project(item, progress=lambda d, t, l: seen.append((d, t)))
    assert res.parts >= 2 and not res.failed
    assert seen[-1][0] == seen[-1][1]            # progress ended at 100%


def test_progress_reports_total_and_cancel(tmp_path):
    (tmp_path / "a.py").write_text("x=1\n" * 3000)
    item = Item(name="n", telegram_chat="1", project_folder=str(tmp_path), static_rules="r")
    calls = []
    res = AnalysisService(FakeLLM(), 1024).analyze_project(
        item, progress=lambda d, t, l: calls.append((d, t)), cancelled=lambda: len(calls) > 2)
    assert res.cancelled and calls[0][0] == 0 and calls[0][1] > 1


def test_runner_timers_count_down_and_stop():
    import time
    from telegram_notifier.domain.models import AppState
    from telegram_notifier.services.runner import MonitorRunner

    item = Item(name="n", telegram_chat="1", project_folder="/p", static_rules="r",
                report_frequency_minutes=2)
    r = MonitorRunner(AppState(items=[item]), lambda e: None)
    assert r.schedule(item) == [("static", False, None, None)]        # stopped: no countdown
    r.start()
    try:
        job, busy, left, since = r.schedule(item)[0]
        assert job == "static" and not busy and 115 < left <= 120 and since is None
    finally:
        r.stop()


def test_ui_text_is_stripped_of_colour_emoji():
    from telegram_notifier.ui.components import format_seconds, safe
    assert safe("ok ✅ 🔒 ⏱ done") == "ok    done"
    assert format_seconds(65) == "01:05" and format_seconds(3600) == "1:00:00"
