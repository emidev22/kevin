"""Application logging powered by Loguru with dimmed SQL query formatting."""

import logging
import sys
from typing import TYPE_CHECKING

from loguru import logger

if TYPE_CHECKING:
    from loguru import Record


class InterceptHandler(logging.Handler):
    """Intercepts standard library logs (SQLAlchemy, Discord.py) and routes them to Loguru."""

    def emit(self, record: logging.LogRecord) -> None:
        """Forward standard library log records to Loguru."""
        try:
            level = logger.level(record.levelname).name
        except ValueError:
            level = record.levelno

        # Find caller from where originated the logged message
        frame, depth = logging.currentframe(), 2
        while frame and frame.f_code.co_filename == logging.__file__:
            if frame.f_back:
                frame = frame.f_back
            depth += 1

        logger.opt(depth=depth, exception=record.exc_info).log(
            level,
            record.getMessage(),
        )


def sql_formatter(record: Record) -> str:
    """Formats SQL queries in dim dark grey while keeping application logs vibrant."""
    # If the log is coming from SQLAlchemy, dim it
    if "sqlalchemy" in (record["name"] or ""):
        return "<dim><black>{time:HH:mm:ss} | {level: <7} | {name} - {message}</black></dim>\n{exception}"

    # Standard clean, vibrant Loguru format for Kevin
    return (
        "<green>{time:HH:mm:ss}</green> | "
        "<level>{level: <7}</level> | "
        "<cyan>{name}</cyan>:<cyan>{function}</cyan> - "
        "<level>{message}</level>\n{exception}"
    )


def setup_logging(enable_sql_logs: bool = True) -> None:
    """Initializes Loguru and captures standard library logs."""
    # 1. Clear default handlers
    logger.remove()

    # 2. Add stdout sink with custom formatter
    logger.add(
        sys.stdout,
        format=sql_formatter,
        colorize=True,
        level="DEBUG" if enable_sql_logs else "INFO",
    )

    # 3. Intercept standard library logging (SQLAlchemy & Discord)
    logging.basicConfig(handlers=[InterceptHandler()], level=0, force=True)

    # 4. Mute noisy external libraries
    logging.getLogger("discord.gateway").setLevel(logging.WARNING)
    logging.getLogger("httpx").setLevel(logging.WARNING)

    if not enable_sql_logs:
        logging.getLogger("sqlalchemy.engine").setLevel(logging.WARNING)


# At the bottom of src/utils/logging.py:
log = logger

__all__ = ["InterceptHandler", "log", "setup_logging"]
