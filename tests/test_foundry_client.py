import json
import unittest

import httpx

from src.integrations.foundry import APIError, FoundryClient, ResponseValidationError


class ClientTests(unittest.IsolatedAsyncioTestCase):
    async def test_queue_response_and_error(self):
        async def handler(request):
            self.assertEqual(request.headers["Authorization"], "Bearer example")
            self.assertEqual(request.url.path, "/api/v1/actors/0123456789abcdef/operations")
            if request.method == "GET":
                return httpx.Response(409, json={"code": "conflict", "message": "Conflict"})
            self.assertEqual(json.loads(request.content)["note"], "Sold one for 25 credits")
            return httpx.Response(
                202,
                json={
                    "id": "op-1",
                    "type": "remove_item",
                    "item_id": "abcdef0123456789",
                    "quantity": 1,
                    "sequence": 1,
                    "created_at": "2026-11-25T00:00:00Z",
                    "status": "pending",
                    "note": "Sold one for 25 credits",
                },
            )

        async with FoundryClient("https://foundry.test", "example", transport=httpx.MockTransport(handler)) as client:
            result = await client.inventory.queue_remove(
                "0123456789abcdef",
                item_id="abcdef0123456789",
                quantity=1,
                operation_id="op-1",
                note="Sold one for 25 credits",
            )
            self.assertEqual(result.status, "pending")
            self.assertEqual(result.note, "Sold one for 25 credits")
            with self.assertRaises(APIError) as error:
                await client.inventory.operations("0123456789abcdef")
            self.assertEqual(error.exception.code, "conflict")

    async def test_invalid_success_response(self):
        async def handler(request):
            return httpx.Response(200, json={"status": "unexpected"})

        async with FoundryClient("https://foundry.test", "example", transport=httpx.MockTransport(handler)) as client:
            with self.assertRaises(ResponseValidationError):
                await client.health()

    async def test_all_public_methods_use_the_versioned_routes(self):
        from src.integrations.foundry.models import FolderUpdate, OwnershipUpdate

        actor_id = "0123456789abcdef"
        item_id = "fedcba9876543210"
        pack_id = "sf2e.equipment"
        item_uuid = f"Compendium.{pack_id}.Item.{item_id}"
        actor_path = f"actors/{actor_id}"
        user = {"id": actor_id, "name": "Test Player", "role": 1}
        folder = {"id": actor_id, "name": "Test Folder"}
        actor = {"id": actor_id, "name": "Test Actor", "type": "character", "ownership": {}}
        item = {"id": item_id, "uuid": item_uuid, "name": "Medpatch", "type": "consumable"}
        operation = {
            "id": "op-1",
            "type": "add_item",
            "item_uuid": item_uuid,
            "quantity": 1,
            "sequence": 1,
            "created_at": "2026-11-25T00:00:00Z",
            "status": "pending",
        }
        expected = None

        async def handler(request):
            method, path, payload = expected
            self.assertEqual(request.method, method)
            self.assertEqual(request.url.path, f"/api/v1/{path}")
            return httpx.Response(200, json=payload)

        async with FoundryClient("https://foundry.test", "example", transport=httpx.MockTransport(handler)) as c:
            cases = [
                (c.health, (), {}, "GET", "health", {"status": "ok"}),
                (c.status, (), {}, "GET", "status", {"connected": True}),
                (c.users.list, (), {}, "GET", "users", [user]),
                (c.users.get, (actor_id,), {}, "GET", f"users/{actor_id}", user),
                (c.users.create, (), {"name": "Test Player"}, "POST", "users", user),
                (c.users.update, (actor_id,), {"name": "Test Player"}, "PATCH", f"users/{actor_id}", user),
                (c.folders.list, (), {}, "GET", "folders", [folder]),
                (c.folders.get, (actor_id,), {}, "GET", f"folders/{actor_id}", folder),
                (c.folders.create, (), {"name": "Test Folder"}, "POST", "folders", folder),
                (
                    c.folders.update,
                    (actor_id, FolderUpdate(name="Renamed")),
                    {},
                    "PATCH",
                    f"folders/{actor_id}",
                    folder,
                ),
                (c.actors.list, (), {}, "GET", "actors", [actor]),
                (c.actors.get, (actor_id,), {}, "GET", actor_path, actor),
                (c.actors.create, (), {"name": "Test Actor"}, "POST", "actors", actor),
                (c.actors.move, (actor_id, None), {}, "PATCH", actor_path, actor),
                (
                    c.actors.update_ownership,
                    (actor_id, OwnershipUpdate(ownership={"default": 0})),
                    {},
                    "PATCH",
                    f"{actor_path}/ownership",
                    actor,
                ),
                (c.inventory.list, (actor_id,), {}, "GET", f"{actor_path}/inventory", [item]),
                (c.inventory.get, (actor_id, item_id), {}, "GET", f"{actor_path}/inventory/{item_id}", item),
                (c.inventory.operations, (actor_id,), {}, "GET", f"{actor_path}/operations", [operation]),
                (c.inventory.operation, (actor_id, "op-1"), {}, "GET", f"{actor_path}/operations/op-1", operation),
                (
                    c.inventory.queue_add,
                    (actor_id,),
                    {"item_uuid": item_uuid, "quantity": 1},
                    "POST",
                    f"{actor_path}/operations",
                    operation,
                ),
                (c.compendiums.list, (), {}, "GET", "compendiums", [{"id": pack_id, "label": "Equipment"}]),
                (c.compendiums.index, (pack_id,), {}, "GET", f"compendiums/{pack_id}/index", [item]),
                (c.compendiums.search, (), {"name": "Medpatch"}, "GET", "items/search", [item]),
                (c.compendiums.resolve, (item_uuid,), {}, "GET", "items/resolve", item),
            ]
            for invoke, args, kwargs, method, path, payload in cases:
                with self.subTest(method=method, path=path):
                    expected = method, path, payload
                    await invoke(*args, **kwargs)
