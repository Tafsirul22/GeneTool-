"""Rotating file logging configuration for GeneTool Workstation."""

from __future__ import annotations
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

from genetool.storage.paths import get_appdata_dir

_LOG_FORMAT = "%(asctime)s [%(levelname)s] %(name)s: %(message)s"
_MAX_BYTES = 5 * 1024 * 1024  # 5 MB per log file
_BACKUP_COUNT = 3


class _RedactingFormatter(logging.Formatter):
    """Never write an NCBI API key or contact e-mail to the log file."""

    def format(self, record: logging.LogRecord) -> str:
        from genetool.providers.redact import redact_secrets
        return redact_secrets(super().format(record))


def get_log_file_path() -> Path:
    """Returns the canonical rotating log file path in the app data directory."""
    log_dir = get_appdata_dir() / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    return log_dir / "genetool.log"


def setup_logging(level: int = logging.INFO) -> Path:
    """Configures root logger with a RotatingFileHandler (idempotent)."""
    log_file = get_log_file_path()
    root_logger = logging.getLogger()
    if root_logger.level == logging.NOTSET or root_logger.level > level:
        root_logger.setLevel(level)

    resolved_target = str(log_file.resolve())
    for h in root_logger.handlers:
        if isinstance(h, RotatingFileHandler) and getattr(h, "baseFilename", None) == resolved_target:
            return log_file

    handler = RotatingFileHandler(
        log_file,
        maxBytes=_MAX_BYTES,
        backupCount=_BACKUP_COUNT,
        encoding="utf-8",
    )
    handler.setLevel(level)
    handler.setFormatter(_RedactingFormatter(_LOG_FORMAT))
    root_logger.addHandler(handler)
    root_logger.info("GeneTool logging initialized at %s", log_file)
    return log_file
