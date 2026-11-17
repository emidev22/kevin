"""Wayfinder acquisition and snapshot path configuration."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Config:
    """Validated options for downloading and storing source snapshots."""

    snapshot_path: Path
    wayfinder_command: str
    wayfinder_system: str
    page_size: int
    min_delay: float
    max_delay: float
    max_retries: int
    timeout: float

    @classmethod
    def from_env(cls) -> Config:
        """Create settings from generic Compendium and Wayfinder environment variables."""
        try:
            config = cls(
                snapshot_path=Path(os.getenv("COMPENDIUM_SNAPSHOT_PATH", "data/compendium")),
                wayfinder_command=os.getenv("WAYFINDER_COMMAND", "wf"),
                wayfinder_system=os.getenv("WAYFINDER_SYSTEM", "sf2e"),
                page_size=int(os.getenv("WAYFINDER_PAGE_SIZE", "50")),
                min_delay=float(os.getenv("WAYFINDER_MIN_DELAY", "1.0")),
                max_delay=float(os.getenv("WAYFINDER_MAX_DELAY", "2.0")),
                max_retries=int(os.getenv("WAYFINDER_MAX_RETRIES", "5")),
                timeout=float(os.getenv("WAYFINDER_TIMEOUT", "60")),
            )
        except ValueError as exc:
            raise ValueError(f"Invalid Wayfinder configuration value: {exc}") from exc
        config.validate()
        return config

    def validate(self) -> None:
        """Reject invalid or unsupported acquisition settings."""
        if not self.wayfinder_command.strip():
            raise ValueError("WAYFINDER_COMMAND must not be empty")
        if self.wayfinder_system != "sf2e":
            raise ValueError("WAYFINDER_SYSTEM must be 'sf2e' for this compendium")
        if self.page_size <= 0:
            raise ValueError("WAYFINDER_PAGE_SIZE must be greater than zero")
        if self.min_delay < 0 or self.max_delay < self.min_delay:
            raise ValueError("WAYFINDER_MIN_DELAY/MAX_DELAY must satisfy 0 <= min <= max")
        if self.max_retries < 0:
            raise ValueError("WAYFINDER_MAX_RETRIES must not be negative")
        if self.timeout <= 0:
            raise ValueError("WAYFINDER_TIMEOUT must be greater than zero")
