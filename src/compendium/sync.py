"""Resumable Wayfinder acquisition into canonical category JSONL snapshots."""

from __future__ import annotations

import hashlib
import json
import logging
import os
import random
import re
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol

from compendium.snapshots import SNAPSHOT_FORMAT, canonical_json
from compendium.wayfinder import WayfinderError

logger = logging.getLogger(__name__)
_CATEGORY_PATTERN = re.compile(r"[a-z0-9][a-z0-9-]*\Z")


class WayfinderSource(Protocol):
    """Minimal Wayfinder interface used by snapshot synchronization."""

    def categories(self) -> dict[str, int | None]:
        """Return available category names and optional entry counts."""
        ...

    def search(self, category: str, limit: int, offset: int) -> list[dict[str, Any]]:
        """Return one page of category entries."""
        ...


@dataclass(frozen=True)
class SyncReport:
    """Actual counts and status for one snapshot synchronization run."""

    status: str
    categories_total: int
    categories_completed: int
    entries_seen: int
    errors: tuple[str, ...]
    duration_seconds: float


class SnapshotSynchronizer:
    """Fetch Wayfinder pages sequentially and atomically replace completed category files."""

    def __init__(
        self,
        snapshot_path: Path | str,
        source: WayfinderSource,
        page_size: int = 50,
        min_delay: float = 1,
        max_delay: float = 2,
        max_retries: int = 5,
        sleeper: Any = time.sleep,
        random_source: Any = random.uniform,
    ) -> None:
        if page_size <= 0 or min_delay < 0 or max_delay < min_delay or max_retries < 0:
            raise ValueError("Invalid synchronization settings")
        self.snapshot_path = Path(snapshot_path)
        self.source = source
        self.page_size = page_size
        self.min_delay = min_delay
        self.max_delay = max_delay
        self.max_retries = max_retries
        self.sleeper = sleeper
        self.random_source = random_source
        self._last_request: float | None = None

    def run(self, category: str | None = None, resume: bool = False) -> SyncReport:
        """Synchronize all categories, one category, or resumable unfinished categories."""
        started = time.monotonic()
        self.snapshot_path.mkdir(parents=True, exist_ok=True)
        category_counts = self.source.categories()
        invalid_categories = [name for name in category_counts if not _CATEGORY_PATTERN.fullmatch(name)]
        if invalid_categories:
            raise ValueError(f"Wayfinder returned unsafe category names: {invalid_categories!r}")
        if category is not None and category not in category_counts:
            raise ValueError(f"Unknown Wayfinder category: {category}")
        selected = {category: category_counts[category]} if category else category_counts
        state = self._read_state() if resume else {"categories": {}}
        errors: list[str] = []
        completed = 0
        entries_seen = 0

        for category_name, expected_count in selected.items():
            progress = state["categories"].get(category_name) if resume else None
            offset = progress["offset"] if progress else 0
            partial_path = self.snapshot_path / f".{category_name}.jsonl.part"
            if progress and progress.get("file") != partial_path.name:
                raise ValueError(f"Invalid resume file for category {category_name!r}")
            if progress and progress.get("expected_count") != expected_count:
                raise ValueError(f"Wayfinder count changed; restart synchronization for {category_name!r}")
            if progress and progress.get("status") == "publishing":
                self._publish_category(category_name, partial_path, progress.get("expected_count"))
                state["categories"].pop(category_name, None)
                self._write_state(state)
                completed += 1
                continue
            if not progress:
                partial_path.write_bytes(b"")
            elif partial_path.exists():
                self._truncate_partial(partial_path, offset)
            elif offset:
                raise ValueError(f"Resume file for category {category_name!r} is missing")
            try:
                logger.info("Fetching category %s from offset %d", category_name, offset)
                mode = "ab" if offset else "wb"
                with partial_path.open(mode) as stream:
                    while expected_count is None or offset < expected_count:
                        page = self._request_page(category_name, offset)
                        if not page:
                            if expected_count is not None and offset != expected_count:
                                raise ValueError(
                                    f"Wayfinder ended {category_name!r} at offset {offset}, "
                                    f"but reported {expected_count} records"
                                )
                            break
                        next_offset = offset + len(page)
                        if expected_count is not None and next_offset > expected_count:
                            raise ValueError(
                                f"Wayfinder returned more than its reported {expected_count} records "
                                f"for {category_name!r}"
                            )
                        for document in page:
                            self._validate_document(document, category_name)
                        for document in page:
                            stream.write((canonical_json(document) + "\n").encode("utf-8"))
                        stream.flush()
                        os.fsync(stream.fileno())
                        offset = next_offset
                        entries_seen += len(page)
                        state["categories"][category_name] = {
                            "file": partial_path.name,
                            "offset": offset,
                            "expected_count": expected_count,
                            "status": "running",
                        }
                        self._write_state(state)
                        if len(page) < self.page_size and (expected_count is None or offset == expected_count):
                            break
                state["categories"][category_name] = {
                    "file": partial_path.name,
                    "offset": offset,
                    "expected_count": expected_count,
                    "status": "publishing",
                }
                self._write_state(state)
                self._publish_category(category_name, partial_path, expected_count)
                state["categories"].pop(category_name, None)
                self._write_state(state)
                completed += 1
            except (OSError, ValueError, WayfinderError) as exc:
                logger.exception("Category %s failed at offset %d", category_name, offset)
                errors.append(f"{category_name}: {exc}")

        if not state["categories"]:
            self._state_path.unlink(missing_ok=True)
        status = "completed" if completed == len(selected) and not errors else "partial"
        return SyncReport(
            status=status,
            categories_total=len(selected),
            categories_completed=completed,
            entries_seen=entries_seen,
            errors=tuple(errors),
            duration_seconds=time.monotonic() - started,
        )

    def _request_page(self, category: str, offset: int) -> list[dict[str, Any]]:
        for attempt in range(self.max_retries + 1):
            if self._last_request is not None:
                self.sleeper(self.random_source(self.min_delay, self.max_delay))
            self._last_request = time.monotonic()
            try:
                return self.source.search(category, self.page_size, offset)
            except WayfinderError as exc:
                message = str(exc).lower()
                transient = any(
                    token in message
                    for token in (
                        "timed out",
                        "temporar",
                        "connection",
                        "network",
                        "failed to fetch",
                        "request failed",
                        "429",
                        "too many requests",
                        "rate",
                    )
                )
                if not transient or attempt == self.max_retries:
                    raise
                delay = (2**attempt) * self.random_source(0.8, 1.2)
                logger.warning(
                    "Wayfinder request failed for %s at offset %d (attempt %d/%d); retrying in %.1fs: %s",
                    category,
                    offset,
                    attempt + 1,
                    self.max_retries,
                    delay,
                    exc,
                )
                self.sleeper(delay)
        raise RuntimeError("Unreachable retry state")

    @staticmethod
    def _validate_document(document: dict[str, Any], category: str) -> None:
        entry_id = document.get("id")
        url = document.get("url")
        if not isinstance(entry_id, str) or not entry_id:
            raise ValueError(f"Wayfinder returned a record without a stable ID for {category!r}")
        if not isinstance(url, str) or not url:
            raise ValueError(f"Wayfinder entry {entry_id!r} has no source URL")

    @property
    def _state_path(self) -> Path:
        return self.snapshot_path / ".sync-state.json"

    def _read_state(self) -> dict[str, Any]:
        if not self._state_path.exists():
            return {"categories": {}}
        try:
            state = json.loads(self._state_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"Unable to read sync state {self._state_path}: {exc}") from exc
        if not isinstance(state, dict) or not isinstance(state.get("categories"), dict):
            raise ValueError(f"Invalid sync state in {self._state_path}")
        for category, progress in state["categories"].items():
            if (
                not isinstance(category, str)
                or not _CATEGORY_PATTERN.fullmatch(category)
                or not isinstance(progress, dict)
                or isinstance(progress.get("offset"), bool)
                or not isinstance(progress.get("offset"), int)
                or progress["offset"] < 0
                or progress.get("status") not in {"running", "publishing"}
            ):
                raise ValueError(f"Invalid resume progress for category {category!r}")
        return state

    def _write_state(self, state: dict[str, Any]) -> None:
        self._write_json_atomic(self._state_path, state)

    def _publish_category(self, category: str, partial_path: Path, expected_count: int | None) -> None:
        destination = self.snapshot_path / f"{category}.jsonl"
        source_path = partial_path if partial_path.exists() else destination
        if not source_path.exists():
            raise ValueError(f"Snapshot data for category {category!r} is missing")

        digest = hashlib.sha256()
        count = 0
        entry_ids: set[str] = set()
        with source_path.open("rb") as stream:
            for line in stream:
                document = json.loads(line)
                self._validate_document(document, category)
                if document["id"] in entry_ids:
                    raise ValueError(f"Duplicate ID {document['id']!r} in category {category!r}")
                entry_ids.add(document["id"])
                digest.update(line)
                count += 1
        if expected_count is not None and count != expected_count:
            raise ValueError(f"Wayfinder reported {expected_count} records for {category!r}, but returned {count}")

        manifest_path = self.snapshot_path / "manifest.json"
        manifest: dict[str, Any]
        if manifest_path.exists():
            try:
                manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as exc:
                raise ValueError(f"Unable to read snapshot manifest {manifest_path}: {exc}") from exc
            if manifest.get("format") != SNAPSHOT_FORMAT or not isinstance(manifest.get("categories"), dict):
                raise ValueError(f"Invalid snapshot manifest in {manifest_path}")
        else:
            manifest = {"format": SNAPSHOT_FORMAT, "categories": {}}
        if source_path == partial_path:
            os.replace(partial_path, destination)
        manifest["categories"][category] = {
            "file": destination.name,
            "entries": count,
            "sha256": digest.hexdigest(),
        }
        manifest["category_count"] = len(manifest["categories"])
        manifest["entry_count"] = self._count_unique_entries(manifest["categories"])
        self._write_json_atomic(manifest_path, manifest)

    @staticmethod
    def _truncate_partial(path: Path, expected_lines: int) -> None:
        """Discard a page written before a crash but not committed to sync state."""
        with path.open("rb+") as stream:
            for _ in range(expected_lines):
                if not stream.readline():
                    raise ValueError(f"Resume file {path} is shorter than its recorded offset")
            boundary = stream.tell()
            stream.truncate(boundary)

    def _count_unique_entries(self, categories: dict[str, Any]) -> int:
        entry_ids: set[str] = set()
        for details in categories.values():
            path = self.snapshot_path / details["file"]
            with path.open(encoding="utf-8") as stream:
                for line in stream:
                    document = json.loads(line)
                    entry_ids.add(document["id"])
        return len(entry_ids)

    @staticmethod
    def _write_json_atomic(path: Path, value: dict[str, Any]) -> None:
        temporary_path: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=path.parent,
                prefix=f".{path.name}.",
                delete=False,
            ) as stream:
                temporary_path = Path(stream.name)
                json.dump(value, stream, ensure_ascii=False, indent=2)
                stream.write("\n")
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary_path, path)
        finally:
            if temporary_path is not None:
                temporary_path.unlink(missing_ok=True)
