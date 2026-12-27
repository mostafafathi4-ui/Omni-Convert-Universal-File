"""Structured JSON logging with path redaction.

Log records carry ``job_id`` and ``stage`` when they are set. Document text is
never logged. The home directory is replaced by ``~`` by default.
"""

from __future__ import annotations

import json
import logging
import logging.handlers
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from omnifile.config import Settings

_HOME = str(Path.home())


def redact(value: Any, *, enabled: bool) -> Any:
    """Replace the home directory prefix in strings and nested containers."""
    if not enabled:
        return value
    if isinstance(value, str):
        return value.replace(_HOME, "~")
    if isinstance(value, Path):
        return str(value).replace(_HOME, "~")
    if isinstance(value, dict):
        return {str(k): redact(v, enabled=enabled) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [redact(v, enabled=enabled) for v in value]
    return value


class JsonFormatter(logging.Formatter):
    def __init__(self, *, redact_paths: bool = True) -> None:
        super().__init__()
        self.redact_paths = redact_paths

    def format(self, record: logging.LogRecord) -> str:
        entry: dict[str, Any] = {
            "time": datetime.fromtimestamp(record.created, UTC).isoformat(
                timespec="milliseconds"
            ),
            "level": record.levelname,
            "logger": record.name,
            "message": redact(record.getMessage(), enabled=self.redact_paths),
        }
        for key in ("job_id", "stage"):
            value = getattr(record, key, None)
            if value is not None:
                entry[key] = value
        extra = getattr(record, "data", None)
        if isinstance(extra, dict):
            entry.update(redact(extra, enabled=self.redact_paths))
        if record.exc_info and record.exc_info[0] is not None:
            entry["exception"] = record.exc_info[0].__name__
        return json.dumps(entry, ensure_ascii=False, default=str)


def setup_logging(
    settings: Settings,
    *,
    stream: Any = None,
    log_file: str | Path | None = None,
) -> logging.Logger:
    """Configure the ``omnifile`` logger and return it."""
    logger = logging.getLogger("omnifile")
    logger.setLevel(getattr(logging, settings.logging.level.upper(), logging.INFO))
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        handler.close()
    formatter = JsonFormatter(redact_paths=settings.logging.redact_paths)
    stream_handler = logging.StreamHandler(stream or sys.stderr)
    stream_handler.setFormatter(formatter)
    logger.addHandler(stream_handler)
    target = log_file or settings.logging.file
    if target:
        path = Path(target)
        path.parent.mkdir(parents=True, exist_ok=True)
        file_handler = logging.handlers.RotatingFileHandler(
            path, maxBytes=2 * 1024 * 1024, backupCount=3, encoding="utf-8"
        )
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)
    logger.propagate = False
    return logger


def get_logger(name: str = "omnifile") -> logging.Logger:
    return logging.getLogger(name)


def log_event(
    logger: logging.Logger,
    event: str,
    *,
    job_id: str | None = None,
    stage: str | None = None,
    level: int = logging.INFO,
    **data: Any,
) -> None:
    """Write one structured event."""
    extra: dict[str, Any] = {"data": {"event": event, **data}}
    if job_id is not None:
        extra["job_id"] = job_id
    if stage is not None:
        extra["stage"] = stage
    logger.log(level, event, extra=extra)
