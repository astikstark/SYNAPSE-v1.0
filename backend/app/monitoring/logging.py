from __future__ import annotations

import logging
import sys
from typing import Any


def configure_logging(level: str = "INFO") -> logging.Logger:
    logger = logging.getLogger("synapse")
    if not logger.handlers:
        handler = logging.StreamHandler(sys.stdout)
        formatter = logging.Formatter(
            "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
        handler.setFormatter(formatter)
        logger.addHandler(handler)
    logger.setLevel(getattr(logging, level.upper(), logging.INFO))
    return logger


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(f"synapse.{name}")


def sanitize_log_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """Redact sensitive fields before logging."""
    sensitive_keys = {"password", "token", "access_token", "refresh_token", "api_key", "secret", "authorization"}
    cleaned: dict[str, Any] = {}
    for k, v in payload.items():
        if any(s in k.lower() for s in sensitive_keys):
            cleaned[k] = "***REDACTED***"
        elif isinstance(v, dict):
            cleaned[k] = sanitize_log_payload(v)
        else:
            cleaned[k] = v
    return cleaned
