"""Minimal JSON-based i18n. Falls back to English, then to the key itself."""
from __future__ import annotations

import json
from pathlib import Path

LANGUAGES = {"pt": "Português", "en": "English"}
_DIR = Path(__file__).parent / "locales"


def _load(lang: str) -> dict[str, str]:
    path = _DIR / f"{lang}.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


class Translator:
    def __init__(self, language: str = "en") -> None:
        self._fallback = _load("en")
        self.language = "en"
        self._table: dict[str, str] = self._fallback
        self.set_language(language)

    def set_language(self, language: str) -> None:
        self.language = language if language in LANGUAGES else "en"
        self._table = _load(self.language)

    def t(self, key: str, **kwargs: object) -> str:
        text = self._table.get(key) or self._fallback.get(key) or key
        try:
            return text.format(**kwargs) if kwargs else text
        except (KeyError, IndexError):
            return text
