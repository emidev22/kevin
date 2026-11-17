"""Export canonical source snapshots as a portable JSON document array."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any

from compendium.snapshots import SnapshotStore


def export_to_json(snapshot_path: Path | str, output_path: Path | str) -> int:
    """Write all unique original documents ordered by stable entry ID."""
    store = SnapshotStore(snapshot_path)
    manifest = store.validate()
    documents: dict[str, dict[str, Any]] = {}
    for category in sorted(manifest["categories"]):
        for document in store.iter_category(category):
            documents.setdefault(document["id"], document)

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=output_path.parent,
            prefix=f".{output_path.name}.",
            delete=False,
        ) as stream:
            temporary_path = Path(stream.name)
            stream.write("[\n")
            for index, entry_id in enumerate(sorted(documents)):
                if index:
                    stream.write(",\n")
                stream.write("  ")
                json.dump(documents[entry_id], stream, ensure_ascii=False)
            stream.write("\n]\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary_path, output_path)
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)
    return len(documents)
