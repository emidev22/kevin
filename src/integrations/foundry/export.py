"""Validation models for the Foundry module's manual character export."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, JsonValue


class System(BaseModel):
    """System identity and version in the export."""

    id: Literal["sf2e"]
    version: str


class Character(BaseModel):
    """Identity and level of the exported character."""

    id: str
    uuid: str
    name: str
    level: int


class Modifier(BaseModel):
    """Individual modifier and its applicability."""

    slug: str
    label: str
    value: float
    type: str
    enabled: bool
    ignored: bool
    predicate: list[JsonValue]
    source: str | None


class Statistic(BaseModel):
    """Prepared statistic and contributing modifiers."""

    slug: str
    label: str
    rank: Literal[0, 1, 2, 3, 4] | None
    modifiers: list[Modifier]


class Check(Statistic):
    """Prepared check total."""

    modifier: float


class Skill(Check):
    """Prepared skill, including Lore."""

    lore: bool


class ArmorClass(Statistic):
    """Prepared Armor Class value."""

    value: int


class Saves(BaseModel):
    """The three prepared saving throws."""

    fortitude: Check
    reflex: Check
    will: Check


class Attributes(BaseModel):
    """The six prepared attribute modifiers."""

    str: float
    dex: float
    con: float
    int: float
    wis: float
    cha: float


class Statistics(BaseModel):
    """Prepared character statistics by category."""

    attributes: Attributes
    skills: dict[str, Skill]
    saves: Saves
    perception: Check
    armorClass: ArmorClass  # noqa: N815 - published export key


class CharacterExport(BaseModel):
    """Versioned export downloaded from a Foundry character sheet."""

    schemaVersion: Literal[1]  # noqa: N815 - published export key
    foundryVersion: str  # noqa: N815 - published export key
    system: System
    exportedAt: datetime  # noqa: N815 - published export key
    actor: Character
    statistics: Statistics
