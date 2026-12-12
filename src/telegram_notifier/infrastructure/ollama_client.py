"""Client for a local Ollama server (https://github.com/ollama/ollama)."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any, Protocol

from ..domain.errors import ContextOverflowError, OllamaError
from .http import HttpError, request_json

# Ollama silently truncates prompts that exceed num_ctx. If the evaluated prompt used
# (almost) the whole window we must assume content was lost and split the input.
OVERFLOW_RATIO = 0.97


class LLMClient(Protocol):
    """Port used by the services; lets tests inject a fake model."""
    def ask_json(self, system: str, user: str) -> dict[str, Any]: ...


@dataclass(frozen=True)
class ModelInfo:
    name: str
    size_bytes: int = 0
    context_length: int = 0       # 0 = unknown

    @property
    def size_label(self) -> str:
        return f"{self.size_bytes / 1e9:.1f} GB" if self.size_bytes else "?"


def classify_http_error(exc: HttpError, model: str = "") -> OllamaError:
    msg = str(exc)
    low = msg.lower()
    if exc.status is None:
        return OllamaError(msg, "unreachable")
    if "requires more system memory" in low or "out of memory" in low or "insufficient memory" in low:
        return OllamaError(msg, "memory")
    if exc.status == 404 or "not found" in low:
        return OllamaError(msg, "model_missing")
    return OllamaError(msg, "http")


class OllamaClient:
    def __init__(self, base_url: str, model: str, context_tokens: int) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.context_tokens = context_tokens

    # ---- discovery ------------------------------------------------------------
    def list_models(self) -> list[ModelInfo]:
        try:
            data = request_json(f"{self.base_url}/api/tags", timeout=10)
        except HttpError as exc:
            raise classify_http_error(exc) from exc
        return sorted((ModelInfo(m.get("name", ""), int(m.get("size", 0))) for m in data.get("models", [])),
                      key=lambda m: m.size_bytes)

    def context_length(self, model: str | None = None) -> int:
        """Maximum context the model supports (0 when unknown)."""
        try:
            data = request_json(f"{self.base_url}/api/show", {"model": model or self.model}, timeout=15)
        except HttpError as exc:
            raise classify_http_error(exc) from exc
        for key, value in (data.get("model_info") or {}).items():
            if key.endswith(".context_length") and isinstance(value, int):
                return value
        return 0

    def preflight(self) -> int:
        """Load the model with the configured context and answer one tiny prompt.

        Catches "not enough memory", missing model and unreachable server *before*
        any job starts. Returns the model's maximum context length (0 = unknown).
        """
        self.ask_json("Reply with JSON.", 'Reply with {"ok": true}')
        return self.context_length()

    # ---- inference ------------------------------------------------------------
    def ask_json(self, system: str, user: str) -> dict[str, Any]:
        payload = {
            "model": self.model,
            "stream": False,
            "format": "json",
            "options": {"num_ctx": self.context_tokens, "temperature": 0.1},
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        }
        try:
            data = request_json(f"{self.base_url}/api/chat", payload, timeout=900)
        except HttpError as exc:
            raise classify_http_error(exc) from exc
        used = int(data.get("prompt_eval_count") or 0)
        if used >= self.context_tokens * OVERFLOW_RATIO:
            raise ContextOverflowError(f"prompt used {used}/{self.context_tokens} tokens")
        return parse_json_loose(data.get("message", {}).get("content", ""))


def parse_json_loose(text: str) -> dict[str, Any]:
    """Models sometimes wrap JSON in prose or code fences; extract the first object."""
    text = text.strip()
    try:
        obj = json.loads(text)
    except ValueError:
        match = re.search(r"\{.*\}", text, re.S)
        if not match:
            raise OllamaError("The model did not return JSON", "bad_json")
        try:
            obj = json.loads(match.group(0))
        except ValueError as exc:
            raise OllamaError("The model returned invalid JSON", "bad_json") from exc
    if not isinstance(obj, dict):
        raise OllamaError("The model returned an unexpected JSON shape", "bad_json")
    return obj
