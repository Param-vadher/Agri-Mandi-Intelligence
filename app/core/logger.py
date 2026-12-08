"""Centralized rotating file and console logging without sensitive data."""

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

from app.config import get_settings


def configure_logging() -> logging.Logger:
    settings = get_settings()
    settings.logs_dir.mkdir(parents=True, exist_ok=True)

    root_logger = logging.getLogger("agrimandi")
    if root_logger.handlers:
        return root_logger

    root_logger.setLevel(logging.DEBUG if settings.DEBUG else logging.INFO)

    formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    app_handler = RotatingFileHandler(
        filename=Path(settings.logs_dir) / "agrimandi.log",
        maxBytes=5 * 1024 * 1024,
        backupCount=5,
        encoding="utf-8",
    )
    app_handler.setLevel(logging.INFO)
    app_handler.setFormatter(formatter)

    security_handler = RotatingFileHandler(
        filename=Path(settings.logs_dir) / "security.log",
        maxBytes=5 * 1024 * 1024,
        backupCount=5,
        encoding="utf-8",
    )
    security_handler.setLevel(logging.INFO)
    security_handler.setFormatter(formatter)

    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.INFO)
    console_handler.setFormatter(formatter)

    root_logger.addHandler(app_handler)
    root_logger.addHandler(console_handler)

    sec_logger = logging.getLogger("agrimandi.security")
    sec_logger.addHandler(security_handler)
    sec_logger.propagate = True

    return root_logger


def get_logger(name: str = "agrimandi") -> logging.Logger:
    configure_logging()
    return logging.getLogger(name)
