"""Async client for the versioned Foundry middleware API."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, TypeVar

import httpx
from pydantic import TypeAdapter, ValidationError

from . import models as m

if TYPE_CHECKING:
    from types import TracebackType

T = TypeVar("T")


class FoundryClientError(Exception):
    """Base exception for middleware requests."""


class TransportError(FoundryClientError):
    """The HTTP request could not complete."""


class APIError(FoundryClientError):
    """A non-success response from the middleware."""

    def __init__(self, status_code: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.code = code


class ResponseValidationError(FoundryClientError):
    """The middleware returned a response incompatible with its contract."""


class FoundryClient:
    """Async HTTP access to the versioned middleware API."""

    def __init__(
        self,
        base_url: str,
        api_key: str,
        *,
        timeout: float | httpx.Timeout = 10,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._http = httpx.AsyncClient(
            base_url=f"{base_url.rstrip('/')}/api/v1/",
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=timeout,
            transport=transport,
        )
        self.users = Users(self)
        self.folders = Folders(self)
        self.actors = Actors(self)
        self.inventory = Inventory(self)
        self.compendiums = Compendiums(self)

    async def __aenter__(self) -> FoundryClient:
        """Return the open client for use in an async context."""
        return self

    async def __aexit__(
        self, exc_type: type[BaseException] | None, exc: BaseException | None, traceback: TracebackType | None
    ) -> None:
        """Close the HTTP client when leaving the context."""
        await self.aclose()

    async def aclose(self) -> None:
        """Close the underlying HTTP client."""
        await self._http.aclose()

    async def _send(
        self,
        method: str,
        path: str,
        *,
        body: m.Request | None = None,
        params: dict[str, Any] | None = None,
    ) -> httpx.Response:
        try:
            response = await self._http.request(
                method,
                path,
                json=body.model_dump(mode="json", exclude_unset=True) if body else None,
                params={key: value for key, value in (params or {}).items() if value is not None},
            )
        except httpx.RequestError as error:
            raise TransportError("Middleware request failed") from error
        if response.is_error:
            try:
                payload = response.json()
                code, message = payload["code"], payload["message"]
                if not isinstance(code, str) or not isinstance(message, str):
                    raise TypeError
            except ValueError, KeyError, TypeError:
                code, message = "unexpected_error", "Middleware returned an unexpected error"
            raise APIError(response.status_code, code, message)
        return response

    async def _request(
        self,
        method: str,
        path: str,
        response_type: type[T],
        *,
        body: m.Request | None = None,
        params: dict[str, Any] | None = None,
    ) -> T:
        response = await self._send(method, path, body=body, params=params)
        try:
            return TypeAdapter(response_type).validate_json(response.content, by_name=True)
        except ValidationError as error:
            raise ResponseValidationError("Middleware response validation failed") from error

    async def health(self) -> m.Health:
        """Check whether the middleware is running."""
        return await self._request("GET", "health", m.Health)

    async def status(self) -> m.Status:
        """Read the Foundry connection and active world."""
        return await self._request("GET", "status", m.Status)


class Users:
    """Read and provision Foundry users."""

    def __init__(self, client: FoundryClient) -> None:
        self._request = client._request

    async def list(self) -> list[m.User]:
        """List available records."""
        return await self._request("GET", "users", list[m.User])

    async def get(self, id: str) -> m.User:
        """Retrieve the requested record by ID."""
        return await self._request("GET", f"users/{id}", m.User)

    async def create(self, *, name: str, id: str | None = None) -> m.User:
        """Create a record with the supplied settings."""
        return await self._request("POST", "users", m.User, body=m.UserCreate(name=name, id=id))

    async def update(self, id: str, *, name: str, color: str | None = None) -> m.User:
        """Update the selected record."""
        return await self._request("PATCH", f"users/{id}", m.User, body=m.UserUpdate(name=name, color=color))


class Folders:
    """Read and maintain actor folders."""

    def __init__(self, client: FoundryClient) -> None:
        self._request = client._request

    async def list(self) -> list[m.Folder]:
        """List available records."""
        return await self._request("GET", "folders", list[m.Folder])

    async def get(self, id: str) -> m.Folder:
        """Retrieve the requested record by ID."""
        return await self._request("GET", f"folders/{id}", m.Folder)

    async def create(self, *, name: str, parent_id: str | None = None, id: str | None = None) -> m.Folder:
        """Create a record with the supplied settings."""
        return await self._request(
            "POST",
            "folders",
            m.Folder,
            body=m.FolderCreate(name=name, parent_id=parent_id, id=id),
        )

    async def update(self, id: str, changes: m.FolderUpdate) -> m.Folder:
        """Update the selected record."""
        return await self._request("PATCH", f"folders/{id}", m.Folder, body=changes)


class Actors:
    """Read and provision characters and their permissions."""

    def __init__(self, client: FoundryClient) -> None:
        self._request = client._request

    async def list(
        self,
        *,
        folder_id: str | None = None,
        type: str | None = None,
        owner_id: str | None = None,
    ) -> list[m.Actor]:
        """List available records."""
        return await self._request(
            "GET",
            "actors",
            list[m.Actor],
            params={
                "folder_id": folder_id,
                "type": type,
                "owner_id": owner_id,
            },
        )

    async def get(self, id: str) -> m.Actor:
        """Retrieve the requested record by ID."""
        return await self._request("GET", f"actors/{id}", m.Actor)

    async def create(
        self,
        *,
        name: str,
        folder_id: str | None = None,
        owner_id: str | None = None,
        id: str | None = None,
    ) -> m.Actor:
        """Create a record with the supplied settings."""
        return await self._request(
            "POST",
            "actors",
            m.Actor,
            body=m.ActorCreate(
                name=name,
                id=id,
                folder_id=folder_id,
                owner_id=owner_id,
            ),
        )

    async def move(self, id: str, folder_id: str | None) -> m.Actor:
        """Move an actor to a folder or to the root."""
        return await self._request("PATCH", f"actors/{id}", m.Actor, body=m.ActorUpdate(folder_id=folder_id))

    async def update_ownership(self, id: str, changes: m.OwnershipUpdate) -> m.Actor:
        """Apply the supplied actor permission changes."""
        return await self._request("PATCH", f"actors/{id}/ownership", m.Actor, body=changes)


class Inventory:
    """Read items and queue inventory operations."""

    def __init__(self, client: FoundryClient) -> None:
        self._request = client._request

    async def list(self, actor_id: str) -> list[m.Item]:
        """List available records."""
        return await self._request("GET", f"actors/{actor_id}/inventory", list[m.Item])

    async def get(self, actor_id: str, item_id: str) -> m.Item:
        """Retrieve the requested record by ID."""
        return await self._request("GET", f"actors/{actor_id}/inventory/{item_id}", m.Item)

    async def operations(self, actor_id: str) -> list[m.Operation]:
        """List saved inventory operations in execution order."""
        return await self._request("GET", f"actors/{actor_id}/operations", list[m.Operation])

    async def operation(self, actor_id: str, operation_id: str) -> m.Operation:
        """Read an inventory operation by ID."""
        return await self._request("GET", f"actors/{actor_id}/operations/{operation_id}", m.Operation)

    async def queue_add(
        self,
        actor_id: str,
        *,
        item_uuid: str,
        quantity: int,
        operation_id: str | None = None,
        note: str | None = None,
    ) -> m.Operation:
        """Queue an addition for approval in Foundry."""
        return await self._request(
            "POST",
            f"actors/{actor_id}/operations",
            m.Operation,
            body=m.AddItem(
                type="add_item",
                item_uuid=item_uuid,
                quantity=quantity,
                operation_id=operation_id,
                note=note,
            ),
        )

    async def queue_remove(
        self,
        actor_id: str,
        *,
        item_id: str,
        quantity: int,
        operation_id: str | None = None,
        note: str | None = None,
    ) -> m.Operation:
        """Queue a removal for approval in Foundry."""
        return await self._request(
            "POST",
            f"actors/{actor_id}/operations",
            m.Operation,
            body=m.RemoveItem(
                type="remove_item",
                item_id=item_id,
                quantity=quantity,
                operation_id=operation_id,
                note=note,
            ),
        )


class Compendiums:
    """Search and resolve Foundry item compendiums."""

    def __init__(self, client: FoundryClient) -> None:
        self._request = client._request
        self._send = client._send

    async def image(self, path: str) -> tuple[str, bytes]:
        """Fetch the MIME type and original bytes of a Foundry image."""
        response = await self._send("GET", "compendium-image", params={"path": path})
        media_type = response.headers.get("content-type", "").split(";", 1)[0]
        if not media_type.startswith("image/") or not response.content:
            raise ResponseValidationError("Middleware did not return a Foundry image")
        return media_type, response.content

    async def list(self) -> list[m.Pack]:
        """List available records."""
        return await self._request("GET", "compendiums", list[m.Pack])

    async def index(self, pack_id: str) -> list[m.Item]:
        """Read an item compendium index."""
        return await self._request("GET", f"compendiums/{pack_id}/index", list[m.Item])

    async def search(
        self,
        *,
        name: str = "",
        type: str | None = None,
        pack_id: str | None = None,
        level: int | None = None,
        limit: int = 100,
    ) -> list[m.Item]:
        """Search compendiums for matching items."""
        return await self._request(
            "GET",
            "items/search",
            list[m.Item],
            params={
                "name": name,
                "type": type,
                "pack_id": pack_id,
                "level": level,
                "limit": limit,
            },
        )

    async def resolve(self, uuid: str) -> m.Item:
        """Resolve an item by its compendium UUID."""
        return await self._request("GET", "items/resolve", m.Item, params={"uuid": uuid})
