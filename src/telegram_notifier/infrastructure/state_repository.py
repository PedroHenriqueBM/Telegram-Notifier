"""Persistence layer: JSON file in the per-user config directory."""
from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

from ..domain.errors import StateError
from ..domain.models import AppState


def default_state_dir() -> Path:
    override = os.environ.get("TELEGRAM_NOTIFIER_HOME")
    if override:
        return Path(override)
    if sys.platform.startswith("win"):
        base = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
        return base / "TelegramNotifier"
    base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    return base / "telegram-notifier"


class StateRepository:
    def __init__(self, directory: Path | None = None) -> None:
        self.directory = directory or default_state_dir()
        self.path = self.directory / "state.json"

    def load(self) -> AppState:
        if not self.path.exists():
            return AppState()
        try:
            return AppState.from_dict(json.loads(self.path.read_text(encoding="utf-8")))
        except (OSError, ValueError, TypeError) as exc:
            # Keep the corrupt file for recovery instead of silently overwriting it.
            backup = self.path.with_suffix(".corrupt")
            try:
                self.path.replace(backup)
            except OSError:
                pass
            raise StateError(f"{exc} (backup: {backup})") from exc

    def save(self, state: AppState) -> None:
        try:
            self.directory.mkdir(parents=True, exist_ok=True)
            fd, tmp = tempfile.mkstemp(dir=self.directory, suffix=".tmp")
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(state.to_dict(), fh, indent=2, ensure_ascii=False)
            if os.name == "posix":
                os.chmod(tmp, 0o600)  # the file contains the bot token
            os.replace(tmp, self.path)  # atomic write
        except OSError as exc:
            raise StateError(str(exc)) from exc
