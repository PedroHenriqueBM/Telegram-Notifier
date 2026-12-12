"""Formats findings and delivers them to the item's Telegram recipient."""
from __future__ import annotations

from ..domain.errors import TelegramError
from ..domain.models import Finding, Item, Severity
from ..infrastructure.telegram_client import Notifier

_ICON = {Severity.INFO: "ℹ️", Severity.LOW: "🟢", Severity.MEDIUM: "🟡",
         Severity.HIGH: "🟠", Severity.CRITICAL: "🔴"}
_ORDER = [Severity.CRITICAL, Severity.HIGH, Severity.MEDIUM, Severity.LOW, Severity.INFO]


def format_findings(title: str, findings: list[Finding]) -> str:
    lines = [title, ""]
    for f in sorted(findings, key=lambda f: _ORDER.index(f.severity)):
        lines.append(f"{_ICON[f.severity]} [{f.severity.value.upper()}] {f.title}")
        lines.append(f"   📍 {f.location}")
        if f.description:
            lines.append(f"   {f.description}")
        if f.recommendation:
            lines.append(f"   ✅ {f.recommendation}")
        lines.append("")
    return "\n".join(lines).strip()


class NotificationService:
    def __init__(self, notifier: Notifier) -> None:
        self.notifier = notifier

    def notify(self, item: Item, text: str) -> TelegramError | None:
        """Send to the item's recipient; returns the error when delivery fails."""
        try:
            self.notifier.send(item.telegram_chat, text)
        except TelegramError as exc:
            return exc
        return None
