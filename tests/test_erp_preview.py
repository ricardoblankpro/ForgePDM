"""Local mapping fixture with exact released source revisions and no ERP connection."""

import socket
from decimal import Decimal
from uuid import uuid4

import pytest
from conftest import create_item
from fastapi.testclient import TestClient

from forgepdm.api.v1.routes import current_user
from forgepdm.domain.entities import LifecycleState
from forgepdm.main import create_app


def release(b, item):
    actor = b.users["editor"]
    b.revisions.check_in(actor, item.current_revision_id)
    b.revisions.transition_lifecycle(actor, item.current_revision_id, LifecycleState.RELEASED)


def mapping(item, code, unit="Nos", target="Nos", factor="1"):
    return dict(
        revision_id=item.current_revision_id,
        item_code=code,
        source_uom=unit,
        uom=target,
        conversion_factor=factor,
    )


def nested(b):
    root = create_item(b, kind="assembly")
    sub = create_item(b, kind="assembly")
    part = create_item(b)

    def lines(parent, entries):
        b.bom.replace_bom(
            b.users["editor"],
            parent.current_revision_id,
            [
                dict(component_revision_id=item.current_revision_id, quantity=q, position=i)
                for i, (item, q) in enumerate(entries, 1)
            ],
        )

    lines(sub, [(part, "2.5")])
    lines(root, [(sub, "3"), (sub, "0.2"), (part, "2")])
    for item in (part, sub, root):
        release(b, item)
    return (
        root,
        sub,
        part,
        [
            mapping(root, "PRODUCT"),
            mapping(sub, "MODULE"),
            mapping(part, "TUBE", "mm", "Meter", "0.001"),
        ],
    )


@pytest.fixture
def client(backend, monkeypatch):
    monkeypatch.setenv("FORGEPDM_FILE_ROOT", str(backend.storage.root))
    app = create_app(backend.database.path)
    with TestClient(app) as api:
        assert (
            api.post(
                f"/api/v1/revisions/{uuid4()}/erp-preview",
                json={"bom_token": "0" * 64, "mappings": []},
            ).status_code
            == 401
        )
        app.dependency_overrides[current_user] = lambda: backend.users["viewer"]
        yield api


def base(root):
    return f"/api/v1/revisions/{root.current_revision_id}"


def payload(client, root, mappings, query=""):
    token = client.get(base(root) + "/bom-report" + query).json()["token"]
    return dict(bom_token=token, mappings=mappings)


def test_nested_preview_preserves_each_occurrence_and_does_no_io(backend, client, monkeypatch):
    b = backend
    root, sub, part, mappings = nested(b)
    b.revisions.create_next_revision(b.users["editor"], part.id, "Newer revision")
    report = client.get(base(root) + "/bom-report").json()

    def snapshot():
        with b.database.connection() as c:
            return tuple(c.iterdump())

    before = snapshot()

    def reject(*args, **kwargs):
        pytest.fail("Preview attempted network access")

    monkeypatch.setattr(socket.socket, "connect", reject)
    url = base(root) + "/erp-preview"
    data = dict(bom_token=report["token"], mappings=mappings)
    response = client.post(url, json=data)
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "no-store"
    result = response.json()
    assert result["ready_for_review"] and not result["findings"]
    assert result["root"]["mapping"] == mappings[0]
    assert result["root"]["mapped_quantity_per_root"] == "1"
    assert result["bom_token"] == report["token"]
    assert [r["path"] for r in result["rows"]] == [r["path"] for r in report["views"]["indented"]]
    leaves = [row for row in result["rows"] if row["item_kind"] == "part"]
    assert len(leaves) == 3
    assert all(
        row["revision_id"] == part.current_revision_id and row["mapping"] == mappings[2]
        for row in leaves
    )
    assert leaves[0]["quantity_per_parent"] == "2.5"
    assert leaves[0]["quantity_per_root"] == "7.5"
    assert [Decimal(row["mapped_quantity_per_root"]) for row in leaves] == list(
        map(Decimal, ["0.0075", "0.0005", "0.002"])
    )
    assert leaves[0]["line_id"] == leaves[1]["line_id"] and leaves[0]["path"] != leaves[1]["path"]
    assert leaves[0]["parent_revision_id"] == sub.current_revision_id
    mappings.reverse()
    assert client.post(url, json=data).json() == result
    mappings[0]["conversion_factor"] = "0.002"
    assert client.post(url, json=data).json()["mapping_token"] != result["mapping_token"]
    assert snapshot() == before


def test_missing_ambiguous_and_invalid_mapping(backend, client):
    root, sub, part, mappings = nested(backend)
    url = base(root) + "/erp-preview"
    data = payload(client, root, mappings)
    mappings[1]["uom"] = None
    mappings.pop()
    result = client.post(url, json=data).json()
    assert not result["ready_for_review"]
    assert {f["code"] for f in result["findings"]} == {"unmapped_item", "unmapped_uom"}
    assert all(row["mapped_quantity_per_root"] is None for row in result["rows"])
    mappings[1]["uom"] = "Nos"
    mappings.append(mapping(part, "module"))
    result = client.post(url, json=data).json()
    assert {f["code"] for f in result["findings"]} == {"ambiguous_item"}
    mappings[-1] = mapping(part, "PART", factor="2")
    assert client.post(url, json=data).json()["findings"][0]["code"] == "invalid_conversion"
    for invalid in ("-1", "0", "NaN", "1e3", 2):
        mappings[-1]["conversion_factor"] = invalid
        assert client.post(url, json=data).status_code == 422
    mappings[-1] = mapping(sub, "SECOND")
    assert client.post(url, json=data).status_code == 422
    mappings[-1]["revision_id"] = str(uuid4())
    assert client.post(url, json=data).status_code == 422


def test_working_incomplete_and_obsolete(backend, client):
    b = backend
    empty = create_item(b, kind="assembly")
    url = base(empty) + "/erp-preview"
    assert client.post(url, json=payload(client, empty, [])).status_code == 409
    release(b, empty)
    result = client.post(url, json=payload(client, empty, [mapping(empty, "EMPTY")])).json()
    assert not result["ready_for_review"] and not result["structure_complete"]
    assert result["findings"][0]["code"] == "incomplete_structure"
    root, _, part, mappings = nested(b)
    b.revisions.transition_lifecycle(
        b.users["editor"], part.current_revision_id, LifecycleState.OBSOLETE
    )
    result = client.post(base(root) + "/erp-preview", json=payload(client, root, mappings)).json()
    assert not result["ready_for_review"]
    assert result["findings"][0]["code"] == "not_released"


def test_token_language_and_hidden_child(backend, client):
    root, _, part, mappings = nested(backend)
    url = base(root) + "/erp-preview"
    query = "?language=en"
    data = payload(client, root, mappings, query)
    assert client.post(url + query, json=data).json()["ready_for_review"]
    assert client.post(url, json=data).status_code == 409
    data["bom_token"] = "a" * 64
    assert client.post(url + query, json=data).status_code == 409
    with backend.database.transaction() as c:
        c.execute("DELETE FROM project_items WHERE item_id=?", (part.id,))
    response = client.post(url, json=data)
    assert response.status_code == 404 and part.current_revision_id not in response.text
