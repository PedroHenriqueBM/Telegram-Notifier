"""Domain models (pure data + business rules, no I/O).

The model mirrors the project diagram:

    Items[] -> Item{ telegram recipient (ONE person), rules{log, static}, report frequency,
                     addresses[log folder, project folder] }

Log monitoring, static analysis and the periodic report are all *optional* and
independent. ``Item`` decides which of them are active from what was declared.
"""
from __future__ import annotations

import re
import uuid
from dataclasses import dataclass, field, asdict
from enum import Enum
from typing import Any


class Severity(str, Enum):
    INFO = "info"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"

    @classmethod
    def parse(cls, value: Any) -> "Severity":
        try:
            return cls(str(value).strip().lower())
        except ValueError:
            return cls.MEDIUM


@dataclass
class Finding:
    """One problem reported by the LLM (log or static analysis)."""
    source: str                 # "log" | "static"
    location: str               # file path (relative when possible)
    severity: Severity
    title: str
    description: str = ""
    recommendation: str = ""

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["severity"] = self.severity.value
        return d

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Finding":
        return cls(
            source=str(d.get("source", "static")),
            location=str(d.get("location", "")),
            severity=Severity.parse(d.get("severity", "medium")),
            title=str(d.get("title", "")),
            description=str(d.get("description", "")),
            recommendation=str(d.get("recommendation", "")),
        )


# Validation error keys (translated by the UI layer through i18n).
ERR_NAME = "err.name_required"
ERR_USERS = "err.users_required"
ERR_USER_INVALID = "err.user_invalid"


def is_chat_id(value: str) -> bool:
    """A person's Telegram chat id is a positive number (usernames do not work with bots)."""
    return bool(re.fullmatch(r"\d+", value.strip()))
ERR_NOTHING = "err.nothing_to_monitor"
ERR_LOG_PAIR = "err.log_pair"
ERR_STATIC_PAIR = "err.static_pair"
ERR_FREQ_NEEDS_PROJECT = "err.freq_needs_project"
ERR_FREQ_INVALID = "err.freq_invalid"


@dataclass
class Item:
    name: str = ""
    telegram_chat: str = ""             # exactly one recipient: a numeric chat id
    log_rules: str = ""
    static_rules: str = ""
    log_folder: str = ""
    project_folder: str = ""
    report_frequency_minutes: int | None = None
    enabled: bool = True
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])

    # ---- capabilities: derived from what the user declared -----------------
    @property
    def monitors_logs(self) -> bool:
        return bool(self.log_folder.strip() and self.log_rules.strip())

    @property
    def can_analyze_project(self) -> bool:
        """Static analysis can be triggered (manually via UI) when both are set."""
        return bool(self.project_folder.strip() and self.static_rules.strip())

    @property
    def has_scheduled_report(self) -> bool:
        """A periodic report only exists when a frequency AND a project are declared."""
        return self.can_analyze_project and bool(self.report_frequency_minutes)

    def validate(self) -> list[str]:
        errors: list[str] = []
        if not self.name.strip():
            errors.append(ERR_NAME)
        if not self.telegram_chat.strip():
            errors.append(ERR_USERS)
        elif not is_chat_id(self.telegram_chat):
            errors.append(ERR_USER_INVALID)
        if bool(self.log_folder.strip()) != bool(self.log_rules.strip()):
            errors.append(ERR_LOG_PAIR)
        if bool(self.project_folder.strip()) != bool(self.static_rules.strip()):
            errors.append(ERR_STATIC_PAIR)
        if not errors and not (self.monitors_logs or self.can_analyze_project):
            errors.append(ERR_NOTHING)
        freq = self.report_frequency_minutes
        if freq is not None:
            if freq <= 0:
                errors.append(ERR_FREQ_INVALID)
            elif not self.can_analyze_project:
                errors.append(ERR_FREQ_NEEDS_PROJECT)
        return errors

    # ---- (de)serialisation --------------------------------------------------
    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Item":
        freq = d.get("report_frequency_minutes")
        legacy = d.get("telegram_users") or [""]      # older versions stored a list
        return cls(
            id=str(d.get("id") or uuid.uuid4().hex[:12]),
            name=str(d.get("name", "")),
            telegram_chat=str(d.get("telegram_chat") or legacy[0]).strip(),
            log_rules=str(d.get("log_rules", "")),
            static_rules=str(d.get("static_rules", "")),
            log_folder=str(d.get("log_folder", "")),
            project_folder=str(d.get("project_folder", "")),
            report_frequency_minutes=int(freq) if freq else None,
            enabled=bool(d.get("enabled", True)),
        )


@dataclass
class Settings:
    bot_token: str = ""
    ollama_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.2"
    context_tokens: int = 4096        # num_ctx sent to Ollama; also drives chunking
    poll_interval_seconds: int = 30   # how often logs are checked
    language: str = "en"
    appearance: str = "system"        # system | light | dark
    default_chat: str = ""            # chat id detected in the wizard; prefilled in new items
    validated_model: str = ""         # model that passed the real load test

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "Settings":
        base = cls()
        return cls(
            bot_token=str(d.get("bot_token", base.bot_token)),
            ollama_url=str(d.get("ollama_url", base.ollama_url)),
            ollama_model=str(d.get("ollama_model", base.ollama_model)),
            context_tokens=int(d.get("context_tokens", base.context_tokens)),
            poll_interval_seconds=int(d.get("poll_interval_seconds", base.poll_interval_seconds)),
            language=str(d.get("language", base.language)),
            appearance=str(d.get("appearance", base.appearance)),
            default_chat=str(d.get("default_chat", base.default_chat)),
            validated_model=str(d.get("validated_model", base.validated_model)),
        )


@dataclass
class AppState:
    settings: Settings = field(default_factory=Settings)
    items: list[Item] = field(default_factory=list)
    history: list[dict[str, Any]] = field(default_factory=list)  # recent findings/events

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": 1,
            "settings": self.settings.to_dict(),
            "items": [i.to_dict() for i in self.items],
            "history": self.history[-200:],
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> "AppState":
        settings = Settings.from_dict(d.get("settings", {}))
        items = [Item.from_dict(i) for i in d.get("items", [])]
        for item in items:    # repair old "@username" recipients with the chat detected during setup
            if not is_chat_id(item.telegram_chat) and is_chat_id(settings.default_chat):
                item.telegram_chat = settings.default_chat
        return cls(
            settings=settings,
            items=items,
            history=list(d.get("history", [])),
        )
