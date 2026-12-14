"""Error types and logging that never leak internal details or secrets to users."""
from __future__ import annotations

import logging
import os
import re

logger = logging.getLogger("finpilot")

GENERIC_MESSAGE = "Something went wrong while processing your request. Please try again."


class FinPilotError(Exception):
    """An error whose message is safe and useful to show to the user."""

    def __init__(self, user_message: str):
        super().__init__(user_message)
        self.user_message = user_message


class FileValidationError(FinPilotError):
    pass


class ExtractionError(FinPilotError):
    pass


class AIServiceError(FinPilotError):
    pass


class ConfigError(FinPilotError):
    pass


def user_message(exc: BaseException) -> str:
    """The text that may be shown to the user for any exception."""
    if isinstance(exc, FinPilotError):
        return exc.user_message
    return GENERIC_MESSAGE


def log_exception(exc: BaseException, context: str) -> None:
    """Log the exception TYPE and context. The message is omitted because it may contain
    document contents; full tracebacks are only written when FINPILOT_DEBUG=1."""
    if os.getenv("FINPILOT_DEBUG") == "1":
        logger.error("%s failed", context, exc_info=exc)
    else:
        logger.error("%s failed: %s", context, type(exc).__name__)


_SECRET_PATTERNS = [
    re.compile(r"AIza[0-9A-Za-z_\-]{20,}"),
    re.compile(r"sk-[A-Za-z0-9_\-]{16,}"),
    re.compile(r"(?i)(api[_-]?key|authorization|bearer|token|secret)(\s*[=:]\s*|\s+)[^\s,;]{6,}"),
]


def redact(text: str) -> str:
    for pattern in _SECRET_PATTERNS:
        text = pattern.sub(lambda m: (m.group(1) + m.group(2) + "[REDACTED]") if m.lastindex and m.lastindex >= 2 else "[REDACTED]", text)
    return text


class RedactingFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = redact(str(record.getMessage()))
        record.args = ()
        return True


def configure_logging() -> None:
    """Idempotent logging set-up with secret redaction on every handler."""
    root = logging.getLogger()
    if not root.handlers:
        logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    for handler in root.handlers:
        if not any(isinstance(f, RedactingFilter) for f in handler.filters):
            handler.addFilter(RedactingFilter())
