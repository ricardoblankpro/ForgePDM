"""Run explicitly with the isolated clients/mcp dependency set."""

import asyncio
import json
import os
import socket
import subprocess
import sys
import threading
import time
from contextlib import asynccontextmanager
from decimal import Decimal
from io import BytesIO
from pathlib import Path
from uuid import uuid4

import httpx
import pytest
import uvicorn
from conftest import TEST_PASSWORD, create_item
from fastapi.responses import RedirectResponse
from forgepdm_mcp import read_token, session_path
from forgepdm_mcp.login import authenticate
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from test_assembly_mass import setup as mass_fixture

from forgepdm.application import requirements
from forgepdm.application.materials import MaterialService
from forgepdm.application.materials import token as properties_token
from forgepdm.domain.entities import DatasetType, ItemKind, LifecycleState
from forgepdm.main import create_app


@pytest.fixture
def api(backend, monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("FORGEPDM_FILE_ROOT", str(backend.storage.root))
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


def executable(name):
    installed = os.environ.get("FORGEPDM_MCP_EXECUTABLE")
    if installed and name == "forgepdm-mcp":
        return installed
    return str(Path(installed or sys.executable).with_name(name))


@asynccontextmanager
async def connect(port, token=None):
    spec = StdioServerParameters(
        command=executable("forgepdm-mcp"),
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


def grant(api, session, scope="read"):
    port, seen = api
    with httpx.Client(trust_env=False) as client:
        result = (
            client.post(
                f"http://127.0.0.1:{port}/api/v1/agent-credentials",
                headers={"Authorization": f"Bearer {session}"},
                json={"name": "Pilot", "scope": scope, "minutes": 15},
            )
            .raise_for_status()
            .json()
        )
    # Account for the fixture's interactive grant separately from agent traffic.
    assert seen.pop() == ("POST", "/api/v1/agent-credentials")
    assert result["scope"] == scope
    return result["token"]


def viewer_token(backend, api):
    session, *_ = backend.auth.login("viewer", TEST_PASSWORD)
    return grant(api, session)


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
            session, user, _ = backend.auth.login(profile, TEST_PASSWORD)
            token = grant(api, session) if profile == "viewer" else session
            async with connect(port, token) as client:
                tools = (await client.list_tools()).tools
                assert {t.name for t in tools} == {
                    "search_items",
                    "list_classifications",
                    "list_revisions",
                    "get_revision",
                    "get_engineering_properties",
                    "get_requirements",
                    "compare_revisions",
                    "get_release_preflight",
                    "get_revision_evidence",
                    "get_bom",
                    "get_bom_report",
                    "get_automatic_bom",
                    "where_used",
                    "search_change_requests",
                    "search_change_orders",
                    "get_change_order",
                    "get_change_impact",
                    "get_revision_impact",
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
                comparison = await read(
                    client,
                    "compare_revisions",
                    revision_id=revision,
                    other_revision_id=newer.id,
                    file_id=file.id,
                )
                assert comparison["left"]["cad"]["file_id"] == file.id
                assert comparison["right"]["revision_id"] == newer.id
                preflight = await read(
                    client,
                    "get_release_preflight",
                    revision_id=revision,
                    require_pdf=True,
                )
                assert not preflight["passed"]
                assert {"missing_pdf", "not_working"} <= {f["code"] for f in preflight["findings"]}
                count = len(seen)
                package = await read(
                    client, "get_revision_evidence", revision_id=revision, require_pdf=True
                )
                assert seen[count:] == [("GET", f"/api/v1/revisions/{revision}/evidence")]
                assert package["revision"]["revision_id"] == revision
                assert package["cad"]["file_id"] == file.id
                assert package["preflight"] == preflight
                assert package["evidence_token"] and package["observed_at"]
                automatic = await read(
                    client, "get_automatic_bom", revision_id=parent.current_revision_id
                )
                assert not automatic["enabled"] and automatic["result"] is None
                bom = await read(client, "get_bom", revision_id=parent.current_revision_id)
                line = bom["lines"][0]
                assert line["quantity"] == "2.5" and line["component_revision_id"] == revision
                usage = await read(client, "where_used", item_id=part.id)
                assert {p["parent_item_id"] for p in usage["parents"]} == (
                    {parent.id, hidden.id} if profile == "admin" else {parent.id}
                )
                assert any(p["line_id"] == line["id"] for p in usage["parents"])
                impact = await read(client, "get_revision_impact", revision_id=revision)
                assert impact["complete"] == (profile == "admin")
                assert any(path[0]["id"] == line["id"] for path in impact["paths"])
                if profile == "viewer":
                    assert hidden.current_revision_id not in str(impact)
                    assert hidden.id not in str(usage)
                    assert not (await read(client, "search_items", query=hidden.number))["items"]
                    for name, args in [
                        ("get_bom", {"revision_id": hidden.current_revision_id}),
                        ("get_revision", {"revision_id": hidden.current_revision_id}),
                        ("get_requirements", {"revision_id": hidden.current_revision_id}),
                        ("get_engineering_properties", {"revision_id": hidden.current_revision_id}),
                        ("get_revision_evidence", {"revision_id": hidden.current_revision_id}),
                        ("get_revision_impact", {"revision_id": hidden.current_revision_id}),
                        ("get_release_preflight", {"revision_id": hidden.current_revision_id}),
                        ("get_bom_report", {"revision_id": hidden.current_revision_id}),
                        ("get_automatic_bom", {"revision_id": hidden.current_revision_id}),
                        (
                            "compare_revisions",
                            {
                                "revision_id": revision,
                                "other_revision_id": hidden.current_revision_id,
                            },
                        ),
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
                    ("search_items", {"lifecycle_state": "draft"}),
                    ("get_bom_report", {"revision_id": revision, "view": "csv"}),
                    (
                        "compare_revisions",
                        {
                            "revision_id": revision,
                            "other_revision_id": newer.id,
                            "other_file_id": "../",
                        },
                    ),
                ]:
                    assert (await client.call_tool(name, args)).isError
                assert len(seen) == before
                await read(client, "search_items", query="../auth/logout?method=POST")
                assert seen[-1] == ("GET", "/api/v1/items")
                count = len(seen)
                assert (await client.call_tool("search_items", {"query": "redirect-test"})).isError
                assert len(seen) == count + 1
                backend.auth.logout(session, user.id)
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
        allowed.add(f"/api/v1/revisions/{rid}")
        allowed.update(
            f"/api/v1/revisions/{rid}/{suffix}"
            for suffix in (
                "bom",
                "bom/automatic",
                "bom-report",
                "compare",
                "release-preflight",
                "evidence",
                "impact",
                "requirements",
                "engineering-properties",
            )
        )
    assert all(method == "GET" and path in allowed for method, path in seen)


def test_catalog_and_nested_rollup(backend, api):
    port, seen = api
    root, child, screw, _, _ = mass_fixture(backend)
    service = MaterialService(backend.database, backend.authorization, backend.revisions)
    service.save_properties(
        backend.users["editor"],
        root.current_revision_id,
        {"classification": "Châssis", "attributes": {"Series": "Kit 42"}},
        properties_token({}),
    )
    token = viewer_token(backend, api)

    async def run():
        async with connect(port, token) as client:
            classes = await read(
                client, "list_classifications", query="assi", project_id=backend.project_id
            )
            assert classes["items"] == [{"classification": "Châssis"}]
            filters = dict(
                project_id=backend.project_id,
                classification="Chassis",
                number_series="A",
                property_name="series",
                property_value="42",
                lifecycle_state="working",
                revision_label="A",
                language="pt-BR",
            )
            page = await read(client, "search_items", **filters)
            assert [i["id"] for i in page["items"]] == [root.id]
            assert not (await read(client, "search_items", material="missing", **filters))["items"]
            exact = {"revision_id": root.current_revision_id}
            props = await read(client, "get_engineering_properties", **exact)
            assert props["specification"]["classification"] == "Châssis"
            nested = await read(client, "get_bom", recursive=True, **exact)
            sub = nested["lines"][0]
            assert sub["component_revision_id"] == child.current_revision_id
            assert sub["quantity"] == "3"
            assert sub["children"][0]["quantity"] == "2.5"
            report = await read(client, "get_bom_report", **exact)
            assert report["structure_complete"] and set(report["views"]) == {"flattened"}
            (row,) = report["views"]["flattened"]
            assert row["component_revision_id"] == screw.current_revision_id
            assert Decimal(row["quantity"]) == Decimal("9.5")
            assert len(row["occurrences"]) == 2
            mass = await read(client, "get_bom_report", view="mass", **exact)
            assert "views" not in mass and mass["token"] == report["token"]
            assert Decimal(mass["mass"]["mass_kg"]) == Decimal("0.08075")
            views = await read(client, "get_bom_report", view="all", **exact)
            assert views["views"]["indented"][1]["quantity"] == "7.5"
            assert views["views"]["flattened"] == [row]

    asyncio.run(run())
    assert all(method == "GET" for method, _ in seen)


def test_requirements_and_change_review(backend, api):
    port, seen = api
    revision = create_item(backend).current_revision_id
    editor = backend.users["editor"]
    with backend.database.transaction() as c:
        for i, value in enumerate(("15", "20")):
            requirements.define(
                c,
                editor,
                revision,
                "CLEARANCE",
                dict(
                    kind="length",
                    unit="mm",
                    minimum=value,
                    nominal=None,
                    maximum=None,
                    expected_version=i,
                    source="Specification",
                    rationale="Tool access",
                    method="inspection",
                ),
            )
    backend.revisions.check_in(editor, revision, "Complete")
    backend.revisions.transition_lifecycle(editor, revision, LifecycleState.RELEASED)
    # Seed the workflow through a separate authenticated HTTP client before starting MCP.
    editor_token, *_ = backend.auth.login("editor", TEST_PASSWORD)
    with httpx.Client(
        base_url=f"http://127.0.0.1:{port}/api/v1/",
        trust_env=False,
        headers={"Authorization": f"Bearer {editor_token}"},
    ) as api_client:

        def seed(route):
            return (
                api_client.post(
                    route,
                    json={
                        "project_id": backend.project_id,
                        "operation_id": str(uuid4()),
                        "revision_ids": [revision],
                        "title": "Check access",
                        "details": {"description": "Confirm minimum clearance."},
                    },
                )
                .raise_for_status()
                .json()
            )

        request = seed("change-requests")
        order = seed("change-orders")
    start = len(seen)
    token = viewer_token(backend, api)

    async def run():
        async with connect(port, token) as client:
            current = await read(client, "get_requirements", revision_id=revision)
            (spec,) = current["requirements"]
            assert spec["minimum"] == "20" and spec["status"] == "unverified"
            past = await read(client, "get_requirements", revision_id=revision, history=True)
            assert [row["minimum"] for row in past["requirements"]] == ["15", "20"]
            package = await read(client, "get_revision_evidence", revision_id=revision)
            assert package["requirements"] == [spec]
            for tool, record in (
                ("search_change_requests", request),
                ("search_change_orders", order),
            ):
                page = await read(client, tool, query=record["number"])
                assert page["items"][0]["id"] == record["id"]
            data = await read(client, "get_change_order", order_id=order["id"])
            assert data["objects"][0]["source_id"] == revision
            impact = await read(client, "get_change_impact", order_id=order["id"])
            assert impact["complete"] and not impact["paths"]

    asyncio.run(run())
    assert all(method == "GET" for method, _ in seen[start:])


def test_separate_proposal_client(backend, api):
    port, seen = api
    revision = create_item(backend).current_revision_id
    session, *_ = backend.auth.login("editor", TEST_PASSWORD)
    reader = grant(api, session)
    writer = grant(api, session, "draft")

    async def observe():
        async with connect(port, reader) as client:
            return await read(client, "get_revision_evidence", revision_id=revision)

    package = asyncio.run(observe())
    proposal = dict(
        operation_id=str(uuid4()),
        project_id=backend.project_id,
        revision_id=revision,
        evidence_token=package["evidence_token"],
        kind="ECR",
        title="Check clearance",
        description="Inspect the hinge.",
    )
    start = len(seen)

    def submit(token, payload, *, ok=False):
        result = subprocess.run(
            [executable("forgepdm-propose"), "--port", str(port)],
            input=payload if isinstance(payload, str) else json.dumps(payload),
            capture_output=True,
            text=True,
            env={**os.environ, "FORGEPDM_MCP_TOKEN": writer, "FORGEPDM_PROPOSAL_TOKEN": token},
            timeout=20,
        )
        assert (result.returncode == 0) == ok, result.stderr
        assert all(key not in result.stdout + result.stderr for key in (reader, writer, session))
        if ok:
            return json.loads(result.stdout)
        assert not result.stdout

    submit("", proposal)
    submit(writer, '{"kind":"ECR","kind":"ECO"}')
    assert len(seen) == start
    submit(reader, proposal)
    submit(writer, {**proposal, "evidence_token": "0" * 64})
    submit(writer, {**proposal, "release": True})
    draft = submit(writer, proposal, ok=True)
    assert draft["kind"] == "ECR" and draft["state"] == "draft"
    assert submit(writer, proposal, ok=True) == draft
    submit(writer, {**proposal, "title": "Different"})
    order = submit(writer, {**proposal, "operation_id": str(uuid4()), "kind": "ECO"}, ok=True)
    assert order["kind"] == "ECO" and order["state"] == "draft"
    assert seen[start:] == [("POST", "/api/v1/agent-proposals")] * 7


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
