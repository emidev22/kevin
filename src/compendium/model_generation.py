"""Generate static category SQLModels from canonical JSONL snapshots."""

from __future__ import annotations

import json
import keyword
import os
import subprocess
import sys
import tempfile
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from compendium.models.category import CATEGORY_BASE_FIELDS
from compendium.snapshots import SnapshotStore
from compendium.table_naming import slug, table_name_for_category

RESERVED_ATTRIBUTES = frozenset({"metadata", "model_config", "model_fields", "table"})


@dataclass(frozen=True)
class ModelGenerationReport:
    """Files and schema details produced by a model-generation check."""

    categories: int
    changed_files: tuple[Path, ...]
    json_fields: int
    optional_fields: int


def _attribute_name(key: str, used: set[str]) -> str:
    name = slug(key)
    if not name.isidentifier() or keyword.iskeyword(name) or name in RESERVED_ATTRIBUTES or name == "id":
        name = f"field_{name}"
    candidate = name
    suffix = 2
    while candidate in used:
        candidate = f"{name}_{suffix}"
        suffix += 1
    used.add(candidate)
    return candidate


def _type_annotation(values: list[Any], present_count: int, total_count: int) -> tuple[str, str]:
    kinds = {
        "null"
        if value is None
        else "boolean"
        if isinstance(value, bool)
        else "integer"
        if isinstance(value, int)
        else "number"
        if isinstance(value, float)
        else "string"
        if isinstance(value, str)
        else "array"
        if isinstance(value, list)
        else "object"
        for value in values
    }
    nullable = "null" in kinds or present_count < total_count
    kinds.discard("null")
    if kinds == {"string"}:
        annotation, sql_type = "str", "String"
    elif kinds == {"boolean"}:
        annotation, sql_type = "bool", "Boolean"
    elif kinds == {"integer"}:
        annotation, sql_type = "int", "Integer"
    elif kinds <= {"integer", "number"} and kinds:
        annotation, sql_type = "float", "Float"
    elif kinds == {"array"}:
        annotation, sql_type = "list[Any]", "JSON"
    elif kinds == {"object"}:
        annotation, sql_type = "dict[str, Any]", "JSON"
    else:
        annotation, sql_type = "Any", "JSON"
    if nullable:
        annotation += " | None"
    return annotation, sql_type


def _render_model(category: str, records: list[dict[str, Any]]) -> tuple[str, str, list[str], list[str]]:
    module = f"{slug(category)}_model"
    class_name = "".join(part.title() for part in slug(category).split("_")) + "Model"
    if not records:
        raise ValueError(f"Cannot generate a model for empty category {category!r}")
    total = len(records)
    keys: set[str] = set()
    for record in records:
        keys.update(record)
    keys.difference_update(CATEGORY_BASE_FIELDS)
    used: set[str] = set()
    definitions: list[str] = []
    json_fields: list[str] = []
    optional_fields: list[str] = []
    sql_types: set[str] = set()
    for key in sorted(keys):
        values = [record[key] for record in records if key in record]
        annotation, sql_type = _type_annotation(values, len(values), total)
        if sql_type == "JSON":
            json_fields.append(key)
        if annotation.endswith("| None"):
            optional_fields.append(key)
        sql_types.add(sql_type)
        attribute = _attribute_name(key, used)
        definitions.extend(
            [
                f"    {attribute}: {annotation} = Field(",
                "        default=None,",
                f"        sa_column=Column({json.dumps(key, ensure_ascii=False)}, {sql_type}, nullable=True),",
                "    )",
            ]
        )
    if not definitions:
        definitions.append("    pass")
    imports = ["from compendium.models.category import CategoryModel", "from sqlmodel import Field"]
    sqlalchemy_names = {"Column"} | sql_types
    imports.insert(0, f"from sqlalchemy import {', '.join(sorted(sqlalchemy_names))}")
    typing_names = ["Any"] if "JSON" in sql_types else []
    if typing_names:
        imports.insert(0, f"from typing import {', '.join(typing_names)}")
    source = f'''"""Generated {category} model from the local Wayfinder data snapshot."""

{chr(10).join(imports)}


class {class_name}(CategoryModel, table=True):
    """Typed record for the Wayfinder {category} category."""

{chr(10).join(definitions)}
'''
    return module, source, json_fields, optional_fields


def generate_models(
    snapshot_path: Path | str,
    output_dir: Path | str,
    *,
    write: bool = False,
) -> ModelGenerationReport:
    """Compare snapshot-derived models with checked-in files; write only when explicitly requested."""
    store = SnapshotStore(snapshot_path)
    manifest = store.validate()
    categories: defaultdict[str, list[dict[str, Any]]] = defaultdict(list)
    for category in sorted(manifest["categories"]):
        categories[category].extend(store.iter_category(category))
    if len({table_name_for_category(category) for category in categories}) != len(categories):
        raise ValueError("Category names collide after conversion to SQL table names")

    output_dir = Path(output_dir)
    generated_dir = output_dir / "generated"
    files: dict[Path, str] = {}
    registry_imports: list[str] = []
    registry_items: list[str] = []
    json_field_count = 0
    optional_field_count = 0
    for category, records in sorted(categories.items()):
        module, source, json_fields, optional_fields = _render_model(category, records)
        files[generated_dir / f"{module}.py"] = source
        class_name = "".join(part.title() for part in slug(category).split("_")) + "Model"
        registry_imports.append(f"from compendium.models.generated.{module} import {class_name}")
        registry_items.append(f"    {json.dumps(category, ensure_ascii=False)}: {class_name},")
        json_field_count += len(json_fields)
        optional_field_count += len(optional_fields)
    files[generated_dir / "__init__.py"] = '"""Generated Wayfinder category models."""\n'
    files[output_dir / "registry.py"] = (
        '"""Static category-to-model registry generated from canonical snapshots."""\n\n'
        "from __future__ import annotations\n\n"
        "from typing import TYPE_CHECKING\n\n"
        "if TYPE_CHECKING:\n"
        "    from compendium.models.category import CategoryModel\n\n"
        + "\n".join(registry_imports)
        + "\n\nCATEGORY_MODELS: dict[str, type[CategoryModel]] = {\n"
        + "\n".join(registry_items)
        + "\n}\nTABLE_MODELS: dict[str, type[CategoryModel]] = {\n"
        + "    model.__tablename__: model for model in CATEGORY_MODELS.values()\n"
        + "}\n"
    )
    files = _format_sources(files, output_dir)

    changed = tuple(
        sorted(
            path
            for path, contents in files.items()
            if not path.is_file() or path.read_text(encoding="utf-8") != contents
        )
    )
    if write:
        for path in changed:
            _write_atomic(path, files[path])
    return ModelGenerationReport(
        categories=len(categories),
        changed_files=changed,
        json_fields=json_field_count,
        optional_fields=optional_field_count,
    )


def _format_sources(files: dict[Path, str], output_dir: Path) -> dict[Path, str]:
    """Apply the repository's Ruff formatting before comparing generated sources."""
    project_config = Path(__file__).resolve().parents[2] / "pyproject.toml"
    try:
        with tempfile.TemporaryDirectory(prefix="compendium-models-") as temporary_directory:
            temporary_root = Path(temporary_directory)
            for path, contents in files.items():
                staged_path = temporary_root / path.relative_to(output_dir)
                staged_path.parent.mkdir(parents=True, exist_ok=True)
                staged_path.write_text(contents, encoding="utf-8")
            for command in (
                [sys.executable, "-m", "ruff", "format", "--config", str(project_config), str(temporary_root)],
                [sys.executable, "-m", "ruff", "check", "--config", str(project_config), "--fix", str(temporary_root)],
            ):
                subprocess.run(command, check=True, capture_output=True, text=True)
            return {path: (temporary_root / path.relative_to(output_dir)).read_text(encoding="utf-8") for path in files}
    except (OSError, subprocess.CalledProcessError) as exc:
        details = (
            "\n".join(part for part in (exc.stdout, exc.stderr) if part).strip()
            if isinstance(exc, subprocess.CalledProcessError)
            else str(exc)
        )
        raise RuntimeError(f"Unable to format generated models with Ruff: {details}") from exc


def _write_atomic(path: Path, contents: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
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
            stream.write(contents)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary_path, path)
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)
