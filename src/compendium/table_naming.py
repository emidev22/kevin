"""Table-name helpers shared by generated models and model generation."""

from __future__ import annotations

import re

UNCOUNTABLE_TABLE_NAMES = frozenset({"ammunition", "armor", "equipment", "rules"})


def slug(value: str) -> str:
    """Convert a name into a lowercase underscore-separated identifier."""
    result = re.sub(r"[^a-zA-Z0-9]+", "_", value).strip("_").lower()
    if not result:
        raise ValueError(f"Name cannot be converted into a valid identifier: {value!r}")
    return result


def table_name_for_category(category: str) -> str:
    """Return a deterministic, internal table name for a Wayfinder category."""
    name = slug(category)
    if name in UNCOUNTABLE_TABLE_NAMES:
        return name
    if name.endswith("y") and len(name) > 1 and name[-2] not in "aeiou":
        return f"{name[:-1]}ies"
    if name.endswith(("s", "x", "z", "ch", "sh")):
        return f"{name}es"
    return f"{name}s"


def table_name_for_model_name(model_name: str) -> str:
    """Derive a category table name from a generated model class name."""
    category_name = model_name.removesuffix("Model")
    category = re.sub(r"(?<!^)(?=[A-Z])", "_", category_name).lower()
    return table_name_for_category(category)
