"""Shared base for category-specific SQLModel records."""

from sqlalchemy import String
from sqlalchemy.orm import declared_attr
from sqlmodel import Field

from compendium.models.metadata import CompendiumModel
from compendium.table_naming import table_name_for_model_name


class CategoryModel(CompendiumModel):
    """Common database-backed interface for every category-specific record."""

    @declared_attr.directive
    @classmethod
    def __tablename__(cls) -> str:  # pyright: ignore[reportIncompatibleVariableOverride]
        """Return the category table name."""
        return table_name_for_model_name(cls.__name__)

    id: str = Field(primary_key=True, foreign_key="compendium.entries.id")
    name: str | None = Field(default=None, sa_type=String, nullable=True)
    category: str | None = Field(default=None, sa_type=String, nullable=True)
    type: str | None = Field(default=None, sa_type=String, nullable=True)
    text: str | None = Field(default=None, sa_type=String, nullable=True)
    markdown: str | None = Field(default=None, sa_type=String, nullable=True)
    url: str | None = Field(default=None, sa_type=String, nullable=True)
    primary_source: str | None = Field(default=None, sa_type=String, nullable=True)


CATEGORY_BASE_FIELDS = frozenset(CategoryModel.model_fields)
