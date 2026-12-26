"""Public REST request and response models."""

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Id = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9]{16}$")]
OperationId = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]{1,80}$")]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=128)]
Quantity = Annotated[int, Field(strict=True, gt=0, le=2**53 - 1)]
Permission = Literal[0, 1, 2, 3]


class Request(BaseModel):
    """Base model for strict REST request bodies."""

    model_config = ConfigDict(extra="forbid")


class UserCreate(Request):
    """Name for a new passwordless player."""

    name: Name
    id: Id | None = None


class UserUpdate(Request):
    """Editable player profile fields."""

    name: Name
    color: Annotated[str, StringConstraints(pattern=r"^#[0-9a-fA-F]{6}$")] | None = None


class User(BaseModel):
    """Foundry user profile."""

    id: Id
    name: str
    role: int
    color: str | None = None


class FolderCreate(Request):
    """Name and optional parent for an actor folder."""

    name: Name
    id: Id | None = None
    parent_id: Id | None = None


class FolderUpdate(Request):
    """Partial actor folder changes."""

    name: Name | None = None
    parent_id: Id | None = None


class Folder(BaseModel):
    """Actor folder and its parent reference."""

    id: Id
    name: str
    parent_id: Id | None = None


class ActorCreate(Request):
    """Name, folder, and owner for a new character."""

    name: Name
    id: Id | None = None
    folder_id: Id | None = None
    owner_id: Id | None = None


class ActorUpdate(Request):
    """Destination folder for an actor move."""

    folder_id: Id | None


class OwnershipUpdate(Request):
    """Permission changes keyed by Foundry user ID."""

    ownership: dict[Id | Literal["default"], Permission]


class Actor(BaseModel):
    """Character or other world actor metadata."""

    id: Id
    name: str
    type: str
    folder_id: Id | None = None
    ownership: dict[str, int]


class AddItem(Request):
    """Request to queue a physical item addition."""

    type: Literal["add_item"]
    operation_id: OperationId | None = None
    item_uuid: str
    quantity: Quantity
    note: str | None = None


class RemoveItem(Request):
    """Request to queue an embedded item removal."""

    type: Literal["remove_item"]
    operation_id: OperationId | None = None
    item_id: Id
    quantity: Quantity
    note: str | None = None


QueueRequest = Annotated[AddItem | RemoveItem, Field(discriminator="type")]


class Operation(BaseModel):
    """Saved inventory request and its current outcome."""

    model_config = ConfigDict(validate_by_name=True)

    id: OperationId
    type: Literal["add_item", "remove_item"]
    item_uuid: str | None = Field(default=None, validation_alias="itemUuid")
    item_id: Id | None = Field(default=None, validation_alias="itemId")
    item_name: str | None = Field(default=None, validation_alias="itemName")
    quantity: Quantity
    note: str | None = None
    sequence: int
    created_at: str = Field(validation_alias="createdAt")
    status: Literal["pending", "executing", "completed", "failed"]
    error: str | None = None
    finished_at: str | None = Field(default=None, validation_alias="finishedAt")


class Item(BaseModel):
    """Physical inventory or compendium item metadata."""

    id: Id
    uuid: str
    name: str
    type: str
    source_uuid: str | None = None
    quantity: int | None = None
    level: int | None = None
    rarity: str | None = None
    price: dict[str, Any] | None = None
    img: str | None = None
    description: str | None = None


class Pack(BaseModel):
    """Available Foundry item compendium."""

    id: str
    label: str


class Status(BaseModel):
    """Foundry connection and active world metadata."""

    connected: bool
    foundry_version: str | None = None
    world_id: str | None = None
    system_id: str | None = None
    system_version: str | None = None


class Health(BaseModel):
    """Middleware liveness response."""

    status: Literal["ok"] = "ok"
