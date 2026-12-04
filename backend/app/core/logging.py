"""Structured JSON logging with credential scrubbing."""

from __future__ import annotations

import json
import logging
import re

_SENSITIVE_PATTERN = re.compile(
    r"(?i)(api[_-]?key|secret|token|password|authorization|gemini_api_key)"
    r"\s*[:=]\s*[^\s,;\"']+"
)
_BEARER_PATTERN = re.compile(r"(?i)bearer\s+[A-Za-z0-9._~+/=-]+")


def scrub_credentials(text: str) -> str:
    """Remove credential-looking fragments from log text."""
    scrubbed = _SENSITIVE_PATTERN.sub(r"\1=***", text)
    return _BEARER_PATTERN.sub("Bearer ***", scrubbed)


class CredentialScrubbingFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = scrub_credentials(str(record.msg))
        if record.args:
            record.args = tuple(
                scrub_credentials(arg) if isinstance(arg, str) else arg for arg in record.args
            )
        return True


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "timestamp": self.formatTime(record, "%Y-%m-%dT%H:%M:%S%z"),
            "level": record.levelname,
            "logger": record.name,
            "message": scrub_credentials(record.getMessage()),
        }
        for key in ("request_id", "method", "path", "status_code", "duration_ms"):
            value = getattr(record, key, None)
            if value is not None:
                payload[key] = value
        if record.exc_info:
            payload["exception"] = scrub_credentials(self.formatException(record.exc_info))
        return json.dumps(payload, ensure_ascii=False)


def configure_logging(level: int = logging.INFO) -> logging.Logger:
    logger = logging.getLogger("mechpulse")
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(JsonFormatter())
        handler.addFilter(CredentialScrubbingFilter())
        logger.addHandler(handler)
        logger.setLevel(level)
        logger.propagate = False
    return logger
