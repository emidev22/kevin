"""Isolated SQLModel metadata owned by the Compendium package."""

from sqlalchemy import MetaData
from sqlmodel import SQLModel


class CompendiumModel(SQLModel):
    """Base for Compendium tables, separate from application-wide SQLModel metadata."""

    metadata = MetaData(schema="compendium")
