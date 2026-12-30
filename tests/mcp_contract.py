"""Run explicitly with the isolated clients/mcp dependency set."""

import asyncio
import os
import socket
import sys
import threading
import time
from contextlib import asynccontextmanager
from decimal import Decimal
from io import BytesIO
from pathlib import Path

import pytest
import uvicorn
from conftest import TEST_PASSWORD, create_item
from fastapi.responses import RedirectResponse
from forgepdm_mcp import read_token, session_path
from forgepdm_mcp.login import authenticate
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from forgepdm.domain.entities import DatasetType, ItemKind, LifecycleState
from forgepdm.main import create_app


@pytest.fixture
def api(backend, monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("FORGEPDM_MCP_TOKEN", raising=False)
    app = create_app(backend.database.path)
    seen = []

    @app.middleware("http")
    async def observe(request, call_next):
        seen.append((request.method, request.url.path))
        if request.query_params.get("q") == "redirect-test":
            return RedirectResponse("/api/v1/auth/logout")
        return await call_next(request)

    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        server = uvicorn.Server(uvicorn.Config(app, log_level="error", ws="none"))
        worker = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        worker.start()
        try:
            for _ in range(200):
                if server.started:
                    break
                time.sleep(0.025)
            assert server.started
            yield port, seen
        finally:
            server.should_exit = True
            worker.join(5)


@asynccontextmanager
async def connect(port, token=None):
    executable = os.environ.get("FORGEPDM_MCP_EXECUTABLE") or Path(sys.executable).with_name(
        "forgepdm-mcp"
    )
    spec = StdioServerParameters(
        command=str(executable),
        args=["--port", str(port)],
        env={"HOME": str(Path.home()), "FORGEPDM_MCP_TOKEN": token or ""},
    )
    async with stdio_client(spec) as streams, ClientSession(*streams) as client:
        await client.initialize()
        yield client


async def read(client, tool, **args):
    result = await client.call_tool(tool, args)
    assert not result.isError, result.content
    return result.structuredContent


def test_client_evidence_and_read_boundary(backend, api):
    port, seen = api
    part = create_item(backend, name="Hinge")
    parent = create_item(backend, kind="assembly", name="Frame")
    admin = backend.users["admin"]
    hidden = backend.items.create_item(
        kind=ItemKind.ASSEMBLY, name="Private cabinet", description="", created_by=admin.id
    )
    editor = backend.users["editor"]
    revision = part.current_revision_id
    dataset, file = backend.datasets.attach_file(
        user=editor,
        revision_id=revision,
        dataset_type=DatasetType.NATIVE_CAD,
        dataset_name="Hinge",
        filename="hinge.FCStd",
        media_type="application/octet-stream",
        source=BytesIO(b"sample"),
    )
    backend.revisions.check_in(editor, revision, "Complete")
    backend.revisions.transition_lifecycle(editor, revision, LifecycleState.RELEASED)
    for user, item in [(editor, parent), (admin, hidden)]:
        backend.bom.replace_bom(
            user,
            item.current_revision_id,
            [{"component_revision_id": revision, "quantity": Decimal("2.5"), "position": 1}],
        )
    newer, _ = backend.revisions.create_next_revision(editor, part.id, "Change")

    async def run():
        for profile in ("admin", "viewer"):
            token, user, _ = backend.auth.login(profile, TEST_PASSWORD)
            async with connect(port, token) as client:
                tools = (await client.list_tools()).tools
                assert {t.name for t in tools} == {
                    "search_items",
                    "list_revisions",
                    "get_revision",
                    "get_bom",
                    "where_used",
                    "search_change_requests",
                    "search_change_orders",
                    "get_change_order",
                    "get_change_impact",
                    "get_revision_changes",
                }
                assert all(t.annotations.readOnlyHint for t in tools)
                changes = await read(client, "get_revision_changes", revision_id=revision)
                assert changes["revision_id"] == revision
                for kind in ("requests", "orders"):
                    assert not (await read(client, "search_change_" + kind, query="absent"))[
                        "items"
                    ]
                for tool in ("get_change_order", "get_change_impact"):
                    assert (await client.call_tool(tool, {"order_id": revision})).isError
                page = await read(client, "search_items", query=part.number)
                assert page["items"][0]["current_revision_id"] == newer.id
                history = await read(client, "list_revisions", item_id=part.id, limit=1, offset=1)
                assert history["items"][0]["id"] == revision
                evidence = await read(client, "get_revision", revision_id=revision)
                assert evidence["revision"]["id"] == revision
                assert evidence["datasets"][0]["dataset_id"] == dataset.id
                assert evidence["datasets"][0]["files"] == [
                    {"file_id": file.id, "content_hash": file.content_hash}
                ]
                bom = await read(client, "get_bom", revision_id=parent.current_revision_id)
                line = bom["lines"][0]
                assert line["quantity"] == "2.5" and line["component_revision_id"] == revision
                usage = await read(client, "where_used", item_id=part.id)
                assert {p["parent_item_id"] for p in usage["parents"]} == (
                    {parent.id, hidden.id} if profile == "admin" else {parent.id}
                )
                assert any(p["line_id"] == line["id"] for p in usage["parents"])
                if profile == "viewer":
                    assert hidden.id not in str(usage)
                    assert not (await read(client, "search_items", query=hidden.number))["items"]
                    for name, args in [
                        ("get_bom", {"revision_id": hidden.current_revision_id}),
                        ("get_revision", {"revision_id": hidden.current_revision_id}),
                        ("where_used", {"item_id": hidden.id}),
                        ("list_revisions", {"item_id": hidden.id}),
                    ]:
                        result = await client.call_tool(name, args)
                        assert result.isError and hidden.name not in str(result)
                before = len(seen)
                for name, args in [
                    ("checkin", {}),
                    ("get_bom", {"revision_id": revision + "/checkout"}),
                    ("search_items", {"query": "a", "limit": 101}),
                ]:
                    assert (await client.call_tool(name, args)).isError
                assert len(seen) == before
                await read(client, "search_items", query="../auth/logout?method=POST")
                assert seen[-1] == ("GET", "/api/v1/items")
                count = len(seen)
                assert (await client.call_tool("search_items", {"query": "redirect-test"})).isError
                assert len(seen) == count + 1
                backend.auth.logout(token, user.id)
                error = await client.call_tool("get_revision", {"revision_id": revision})
                assert error.isError and token not in str(error)

    asyncio.run(run())
    allowed = {"/api/v1/items", f"/api/v1/revisions/{revision}/datasets"}
    allowed.update(
        {
            "/api/v1/change-requests",
            "/api/v1/change-orders",
            f"/api/v1/change-orders/{revision}",
            f"/api/v1/change-orders/{revision}/impact",
            f"/api/v1/revisions/{revision}/changes",
        }
    )
    for item in (part, hidden):
        allowed.update(
            {f"/api/v1/items/{item.id}/revisions", f"/api/v1/items/{item.id}/where-used"}
        )
    for rid in (revision, hidden.current_revision_id, parent.current_revision_id):
        allowed.update({f"/api/v1/revisions/{rid}", f"/api/v1/revisions/{rid}/bom"})
    assert all(method == "GET" and path in allowed for method, path in seen)


def test_terminal_session_and_revocation(api, monkeypatch):
    port, seen = api
    monkeypatch.setattr("builtins.input", lambda prompt: "viewer")
    monkeypatch.setattr("forgepdm_mcp.login.getpass", lambda prompt: TEST_PASSWORD)

    async def run():
        async with connect(port) as client:
            assert (await client.call_tool("search_items", {"query": "test"})).isError
            assert not seen
            authenticate("login", port)
            assert read_token(port)
            path = session_path(port)
            assert path.stat().st_mode & 0o777 == 0o600
            await read(client, "search_items", query="test")
            path.chmod(0o644)
            assert (await client.call_tool("search_items", {"query": "test"})).isError
            path.chmod(0o600)
            authenticate("logout", port)
            assert not path.exists()
            assert (await client.call_tool("search_items", {"query": "test"})).isError

    asyncio.run(run())
    assert seen == [
        ("POST", "/api/v1/auth/login"),
        ("GET", "/api/v1/items"),
        ("POST", "/api/v1/auth/logout"),
    ]
