"""Application logging powered by Loguru."""

from __future__ import annotations

import logging
import sys
from typing import TYPE_CHECKING

from loguru import logger

if TYPE_CHECKING:
    from loguru import Record


# Categories allowed through the console sink.
ENABLED_LOG_TYPES = {"APP", "DISCORD", "LIBRARY", "SQL"}

# Minimum severity per category.
LOG_LEVELS = {
    "APP": "INFO",
    "LIBRARY": "INFO",
    "SQL": "DEBUG",
    "DISCORD": "WARNING",
    "HTTP": "WARNING",
}


class InterceptHandler(logging.Handler):
    """Forward standard-library logs to Loguru."""

    def emit(self, record: logging.LogRecord) -> None:
        """Forward a standard-library record with its original category."""
        try:
            level = logger.level(record.levelname).name
        except ValueError:
            level = record.levelno

        name = record.name

        if name.startswith("sqlalchemy"):
            log_type = "SQL"
        elif name.startswith("discord"):
            log_type = "DISCORD"
        elif name.startswith("httpx"):
            log_type = "HTTP"
        else:
            log_type = "LIBRARY"

        # Find the original caller outside Python's logging machinery.
        frame = logging.currentframe()
        depth = 0

        while frame:
            filename = frame.f_code.co_filename

            if depth > 0 and filename != logging.__file__:
                break

            frame = frame.f_back
            depth += 1

        logger.opt(
            depth=depth,
            exception=record.exc_info,
        ).bind(
            stdlib_name=name,
            log_type=log_type,
        ).log(
            level,
            record.getMessage(),
        )


def intercept_filter(record: Record) -> bool:
    """Filter records by category, severity, and noisy messages."""
    extra = record["extra"]
    log_type = extra.get("log_type", "APP")
    message = record["message"]

    if log_type not in ENABLED_LOG_TYPES:
        return False

    # Apply category-specific severity thresholds.
    minimum_level = LOG_LEVELS.get(log_type, "INFO")
    if record["level"].no < logger.level(minimum_level).no:
        return False

    # Suppress known noisy messages.
    if "voice will NOT be supported" in message:
        return False

    return not ("Dispatching event" in message or "Processed a chunk" in message)


def sql_formatter(record: Record) -> str:
    """Format logs with their category and dim SQL output."""
    log_type = record["extra"].get("log_type", "APP")

    if log_type == "SQL":
        return (
            "<dim><black>{time:HH:mm:ss} | "
            "{extra[log_type]} | {level: <7} | "
            "{name} - {message}</black></dim>\n"
            "{exception}"
        )

    return (
        "<green>{time:HH:mm:ss}</green> | "
        "{extra[log_type]} | "
        "<level>{level: <7}</level> | "
        "<cyan>{name}</cyan>:<cyan>{function}</cyan> - "
        "<level>{message}</level>\n"
        "{exception}"
    )


def setup_logging(enable_sql_logs: bool = True) -> None:
    """Configure Loguru and intercept standard-library logging."""
    # Configure SQL verbosity independently of other categories.
    LOG_LEVELS["SQL"] = "DEBUG" if enable_sql_logs else "WARNING"

    # Reset Loguru's default sink.
    logger.remove()

    logger.add(
        sys.stdout,
        format=sql_formatter,
        filter=intercept_filter,
        colorize=True,
        level="DEBUG",
        backtrace=False,
        diagnose=False,
    )

    # Replace root handlers to prevent duplicate standard-library output.
    logging.basicConfig(
        handlers=[InterceptHandler()],
        level=logging.NOTSET,
        force=True,
    )
    logger.configure(extra={"log_type": "APP"})

    # Let our category filter control severity for intercepted libraries.
    for name in (
        "sqlalchemy",
        "discord",
        "httpx",
    ):
        logging.getLogger(name).setLevel(logging.NOTSET)


# Application code can import `log` directly.
log = logger

__all__ = [
    "InterceptHandler",
    "log",
    "setup_logging",
]
