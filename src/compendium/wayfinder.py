"""Subprocess client for the installed Wayfinder CLI."""

from __future__ import annotations

import json
import logging
import shlex
import shutil
import subprocess
from collections.abc import Callable
from typing import Any

logger = logging.getLogger(__name__)

Runner = Callable[..., subprocess.CompletedProcess[str]]


class WayfinderError(RuntimeError):
    """Raised when Wayfinder cannot produce a valid response."""


class WayfinderClient:
    """Run Wayfinder commands and validate their JSON responses."""

    def __init__(
        self,
        command: str = "wf",
        system: str = "sf2e",
        timeout: float = 60,
        runner: Runner = subprocess.run,
    ) -> None:
        self.command = shlex.split(command)
        self.system = system
        self.timeout = timeout
        self.runner = runner
        if not self.command:
            raise ValueError("Wayfinder command must not be empty")

    def check_installed(self) -> None:
        """Raise a clear error if the executable is unavailable."""
        if shutil.which(self.command[0]) is None:
            raise WayfinderError(f"Wayfinder executable not found: {self.command[0]}")

    def categories(self) -> dict[str, int | None]:
        """Return dynamically discovered categories and optional entry counts."""
        result = self._json("categories")
        if not isinstance(result, dict):
            raise WayfinderError("Wayfinder categories response must be a JSON object")
        categories: dict[str, int | None] = {}
        for name, count in result.items():
            if not isinstance(name, str) or not name:
                raise WayfinderError("Wayfinder returned an invalid category name")
            if count is not None and (isinstance(count, bool) or not isinstance(count, int) or count < 0):
                raise WayfinderError(f"Wayfinder returned an invalid count for category {name!r}")
            categories[name] = count
        return categories

    def search(self, category: str, limit: int, offset: int) -> list[dict[str, Any]]:
        """Fetch one page of category entries."""
        if not category or "/" in category:
            raise ValueError("Category must be a non-empty category name")
        if limit <= 0 or offset < 0:
            raise ValueError("limit must be positive and offset must not be negative")
        result = self._json("search", f"{category}/", "--limit", str(limit), "--offset", str(offset))
        if not isinstance(result, list) or any(not isinstance(item, dict) for item in result):
            raise WayfinderError(f"Wayfinder search response for {category!r} must be a JSON array of objects")
        return result

    def _json(self, *arguments: str) -> Any:
        """Execute one CLI request and decode its JSON output."""
        self.check_installed()
        command = [*self.command, f"--{self.system}", "--format", "json", *arguments]
        try:
            result = self.runner(
                command,
                capture_output=True,
                text=True,
                timeout=self.timeout,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise WayfinderError(f"Wayfinder command timed out after {self.timeout:g} seconds") from exc
        except OSError as exc:
            raise WayfinderError(f"Unable to execute Wayfinder: {exc}") from exc
        if result.returncode:
            detail = result.stderr.strip() or result.stdout.strip() or "no error output"
            raise WayfinderError(f"Wayfinder exited with status {result.returncode}: {detail}")
        try:
            return json.loads(result.stdout)
        except json.JSONDecodeError as exc:
            logger.debug("Malformed Wayfinder JSON output: %s", result.stdout[:500])
            raise WayfinderError(f"Wayfinder returned malformed JSON: {exc}") from exc
