"""Domain-level exceptions. Layers above translate them into user-facing messages."""


class NotifierError(Exception):
    """Base class for every expected application error."""


class OllamaError(NotifierError):
    """Ollama server unreachable or returned an invalid answer.

    ``code`` lets the UI show a friendly, translated explanation:
    unreachable | model_missing | memory | bad_json | http
    """

    def __init__(self, message: str, code: str = "http") -> None:
        super().__init__(message)
        self.code = code


class ContextOverflowError(OllamaError):
    """The prompt filled (and was probably truncated by) the model context window."""

    def __init__(self, message: str = "context overflow") -> None:
        super().__init__(message, "context")


class TelegramError(NotifierError):
    """Telegram Bot API call failed.

    ``code``: unauthorized | chat_not_found | cannot_initiate | blocked | unreachable | http
    """

    def __init__(self, message: str, code: str = "http") -> None:
        super().__init__(message)
        self.code = code


class StateError(NotifierError):
    """Persisted state could not be read or written."""
