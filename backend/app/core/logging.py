import json
import logging
import re
import sys
from datetime import datetime, timezone
from app.core.config import settings

_SENSITIVE_PATTERN = re.compile(
    r"(?i)(bearer\s+[a-z0-9\-_\.]+|(?:password|secret_key|webhook_secret|token)=[^\s,&]+)"
)


def _redact(message: str) -> str:
    return _SENSITIVE_PATTERN.sub("[REDACTED]", message)


class ColouredFormatter(logging.Formatter):
    """Clean formatted output for local console with secret redaction."""
    grey = "\x1b[38;20m"
    yellow = "\x1b[33;20m"
    red = "\x1b[31;20m"
    bold_red = "\x1b[31;1m"
    cyan = "\x1b[36;20m"
    reset = "\x1b[0m"

    format_str = "%(asctime)s | %(levelname)-8s | %(name)s:%(funcName)s:%(lineno)d - %(message)s"

    FORMATS = {
        logging.DEBUG: grey + format_str + reset,
        logging.INFO: cyan + format_str + reset,
        logging.WARNING: yellow + format_str + reset,
        logging.ERROR: red + format_str + reset,
        logging.CRITICAL: bold_red + format_str + reset,
    }

    def format(self, record: logging.LogRecord) -> str:
        log_fmt = self.FORMATS.get(record.levelno, self.format_str)
        formatter = logging.Formatter(log_fmt, datefmt="%Y-%m-%d %H:%M:%S")
        return _redact(formatter.format(record))


class JsonLogFormatter(logging.Formatter):
    """Structured single-line JSON log formatter for staging and production aggregation."""

    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "function": record.funcName,
            "line": record.lineno,
            "environment": settings.ENVIRONMENT,
            "version": settings.VERSION,
            "message": _redact(record.getMessage()),
        }
        if record.exc_info:
            payload["exception"] = _redact(self.formatException(record.exc_info))
        return json.dumps(payload, ensure_ascii=False)


def setup_logging() -> None:
    """Configure root logger for structured logging across application."""
    log_level = logging.DEBUG if settings.DEBUG else logging.INFO

    root_logger = logging.getLogger()
    root_logger.setLevel(log_level)

    if root_logger.hasHandlers():
        root_logger.handlers.clear()

    handler = logging.StreamHandler(sys.stdout)
    handler.setLevel(log_level)
    use_json = (
        settings.LOG_FORMAT.strip().lower() == "json"
        or settings.ENVIRONMENT.strip().lower() != "development"
    )
    handler.setFormatter(JsonLogFormatter() if use_json else ColouredFormatter())
    root_logger.addHandler(handler)

    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)
    logging.getLogger("asyncio").setLevel(logging.WARNING)


def get_logger(name: str) -> logging.Logger:
    """Retrieve named logger."""
    return logging.getLogger(name)
