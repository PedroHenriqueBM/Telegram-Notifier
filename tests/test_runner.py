import time

from telegram_notifier.domain.models import AppState, Item
from telegram_notifier.services.runner import MonitorRunner


def wait_until(cond, timeout=5):
    end = time.time() + timeout
    while not cond() and time.time() < end:
        time.sleep(0.02)
    assert cond()


def test_interval_is_counted_from_the_end_of_a_run():
    item = Item(name="n", telegram_chat="1", project_folder="/p", static_rules="r",
                report_frequency_minutes=2)
    runner = MonitorRunner(AppState(items=[item]), lambda e: None)
    runner._spawn(item, "static", lambda i: time.sleep(0.3))
    assert runner.schedule(item)[0][1] is True                 # running
    wait_until(lambda: not runner.is_busy(item))
    kind, busy, _wait, last = runner.schedule(item)[0]
    assert (kind, busy) == ("static", False) and last < 1
    assert 118 < runner._next_report[item.id] - time.monotonic() <= 120
