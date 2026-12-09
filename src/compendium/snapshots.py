"""Validated, category-organized JSONL snapshots of Wayfinder documents."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Iterator

SNAPSHOT_FORMAT = "compendium-wayfinder-jsonl-v1"
_CATEGORY_PATTERN = re.compile(r"[a-z0-9][a-z0-9-]*\Z")


def canonical_json(document: dict[str, Any]) -> str:
    """Serialize a source document consistently for snapshots and content hashes."""
    return json.dumps(document, ensure_ascii=False, separators=(",", ":"))


class SnapshotStore:
    """Read and validate the on-disk Wayfinder snapshot set."""

    def __init__(self, root: Path | str) -> None:
        self.root = Path(root)
        self.manifest_path = self.root / "manifest.json"
        self._validated_manifest: dict[str, Any] | None = None

    def validate(self) -> dict[str, Any]:
        """Validate every snapshot file, checksum, record, and manifest count."""
        try:
            manifest = json.loads(self.manifest_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"Unable to read snapshot manifest {self.manifest_path}: {exc}") from exc
        if not isinstance(manifest, dict) or manifest.get("format") != SNAPSHOT_FORMAT:
            raise ValueError(f"Unsupported snapshot manifest format in {self.manifest_path}")
        categories = manifest.get("categories")
        if not isinstance(categories, dict) or manifest.get("category_count") != len(categories):
            raise ValueError("Snapshot manifest has an invalid category list or count")

        known_documents: dict[str, str] = {}
        for category, details in sorted(categories.items()):
            if not isinstance(category, str) or not _CATEGORY_PATTERN.fullmatch(category):
                raise ValueError(f"Invalid category in snapshot manifest: {category!r}")
            if not isinstance(details, dict):
                raise ValueError(f"Invalid snapshot metadata for category {category!r}")
            filename = details.get("file")
            if not isinstance(filename, str) or filename != f"{category}.jsonl":
                raise ValueError(f"Snapshot filename for category {category!r} must be {category}.jsonl")
            snapshot_path = self.root / filename
            digest = hashlib.sha256()
            count = 0
            category_ids: set[str] = set()
            try:
                with snapshot_path.open("rb") as stream:
                    for line_number, line in enumerate(stream, start=1):
                        if not line.endswith(b"\n"):
                            raise ValueError(f"{snapshot_path}:{line_number}: missing final newline")
                        try:
                            document = json.loads(line)
                        except json.JSONDecodeError as exc:
                            raise ValueError(f"{snapshot_path}:{line_number}: invalid JSON: {exc}") from exc
                        if not isinstance(document, dict):
                            raise ValueError(f"{snapshot_path}:{line_number}: expected a JSON object")
                        entry_id = document.get("id")
                        if not isinstance(entry_id, str) or not entry_id:
                            raise ValueError(f"{snapshot_path}:{line_number}: missing stable string id")
                        if entry_id in category_ids:
                            raise ValueError(f"{snapshot_path}:{line_number}: duplicate ID {entry_id!r}")
                        category_ids.add(entry_id)
                        url = document.get("url")
                        if not isinstance(url, str) or not url:
                            raise ValueError(f"{snapshot_path}:{line_number}: missing source URL")
                        serialized = canonical_json(document)
                        previous = known_documents.setdefault(entry_id, serialized)
                        if previous != serialized:
                            raise ValueError(f"Entry {entry_id!r} has conflicting documents across snapshots")
                        digest.update(line)
                        count += 1
            except OSError as exc:
                raise ValueError(f"Unable to read snapshot file {snapshot_path}: {exc}") from exc
            if count != details.get("entries"):
                raise ValueError(
                    f"Snapshot {snapshot_path} contains {count} records; manifest says {details.get('entries')}"
                )
            if digest.hexdigest() != details.get("sha256"):
                raise ValueError(f"Snapshot checksum mismatch for {snapshot_path}")

        if len(known_documents) != manifest.get("entry_count"):
            raise ValueError(
                f"Snapshot set contains {len(known_documents)} unique entries; "
                f"manifest says {manifest.get('entry_count')}"
            )
        self._validated_manifest = manifest
        return manifest

    def iter_category(self, category: str) -> Iterator[dict[str, Any]]:
        """Yield parsed documents from a category snapshot after validation."""
        manifest = self._validated_manifest or self.validate()
        details = manifest["categories"].get(category)
        if details is None:
            raise ValueError(f"Unknown snapshot category: {category!r}")
        with (self.root / details["file"]).open(encoding="utf-8") as stream:
            for line in stream:
                yield json.loads(line)
