"""Current-revision filters and classification share catalog and engineering permissions."""

from uuid import uuid4

import pytest
from conftest import TEST_PASSWORD, create_item
from fastapi.testclient import TestClient

from forgepdm.application.catalog import CatalogService
from forgepdm.application.descriptions import DescriptionService
from forgepdm.application.materials import MaterialService, token
from forgepdm.domain.entities import Conflict, ItemKind, LifecycleState


def _private(backend):
    return backend.items.create_item(
        kind=ItemKind.PART,
        name="Restricted",
        description="",
        created_by=backend.users["admin"].id,
    )


@pytest.fixture
def properties(backend):
    return MaterialService(backend.database, backend.authorization, backend.revisions)


@pytest.fixture
def api(backend, monkeypatch, tmp_path):
    monkeypatch.setenv("FORGEPDM_FILE_ROOT", str(tmp_path / "api-files"))
    from forgepdm.main import create_app

    with TestClient(create_app(backend.database.path)) as client:
        yield client


def _login(client, name):
    response = client.post("/api/v1/auth/login", json={"username": name, "password": TEST_PASSWORD})
    client.headers["Authorization"] = "Bearer " + response.json()["access_token"]


def _release(backend, item):
    editor = backend.users["editor"]
    backend.revisions.check_in(editor, item.current_revision_id)
    backend.revisions.transition_lifecycle(
        editor, item.current_revision_id, LifecycleState.RELEASED
    )


def _stock(backend):
    return backend.items.create_item(
        kind=ItemKind.PART,
        number_series="M",
        name="Aço S235",
        description="",
        created_by=backend.users["editor"].id,
        physical_material={
            "version": 1,
            "source_uuid": str(uuid4()),
            "name": "Carbon steel",
            "density_kg_m3": "7850",
        },
    )


def test_filters_intersect_on_one_visible_current_revision(backend, properties, api):
    editor = backend.users["editor"]
    desc = DescriptionService(backend.database, backend.authorization, backend.revisions)
    stock = _stock(backend)
    first, other_class, no_stock, working = [create_item(backend) for _ in range(4)]
    for item in (first, other_class, no_stock, working):
        rid = item.current_revision_id
        if item != no_stock:
            desc.save(editor, rid, "", stock.current_revision_id, desc.read(editor, rid)["token"])
        properties.save_properties(
            editor,
            rid,
            {
                "classification": "Shaft" if item == other_class else "Suporte",
                "attributes": {"Têmpera": True, "Origin": "Shop 1"},
            },
            token({}),
        )
        if item != working:
            _release(backend, item)

    # Changing a Working M entry must leave the P snapshot intact.
    desc.save(
        editor,
        stock.current_revision_id,
        "S355",
        None,
        desc.read(editor, stock.current_revision_id)["token"],
    )
    _login(api, "viewer")
    filters = {
        "project_id": backend.project_id,
        "classification": "SUPORTE",
        "lifecycle_state": "released",
        "revision_label": "a",
        "material": "aco",
        "number_series": "P",
        "language": "pt-BR",
        "limit": 1,
    }

    def search(**changes):
        response = api.get("/api/v1/items", params=filters | changes)
        assert response.status_code == 200, response.text
        return response.json()

    result = search()
    assert not result["has_more"]
    (row,) = result["items"]
    assert row["id"] == first.id
    assert row["material_number"] == stock.number and row["material_description"] == "Aço S235"
    assert row["physical_material_name"] == "Carbon steel"
    assert row["classification"] == "Suporte" and "localized_description" in row
    assert search(material=stock.number, property_name="tempera", property_value="TRUE") == result
    assert search(material="carbon", property_value="shop") == result
    assert search(property_name="origin", property_value="true")["items"] == []
    assert search(material="S355")["items"] == []
    assert search(material="")["has_more"]
    assert search(classification="suport")["items"] == []
    assert search(lifecycle_state="working")["items"][0]["id"] == working.id
    backend.revisions.create_next_revision(editor, first.id, "B")
    assert search()["items"] == []
    assert search(lifecycle_state="working", revision_label="B")["items"][0]["id"] == first.id


def test_restricted_rows_do_not_affect_suggestions_or_pagination(backend, properties, api):
    admin, editor = backend.users["admin"], backend.users["editor"]
    for label in ("Gear", "Secret"):
        properties.save_classification(
            admin, _private(backend).current_revision_id, label, token({})
        )
    for label in ("Éixo", "EIXO", "Gear"):
        properties.save_classification(
            editor, create_item(backend).current_revision_id, label, token({})
        )
    path = "/api/v1/items/classifications"
    assert api.get(path).status_code == 401
    _login(api, "viewer")
    first = api.get(path, params={"limit": 1}).json()
    second = api.get(path, params={"limit": 1, "offset": 1}).json()
    assert first["items"] == [{"classification": "EIXO"}] and first["has_more"]
    assert second["items"] == [{"classification": "Gear"}] and not second["has_more"]
    assert api.get(path, params={"q": "eix"}).json()["items"] == first["items"]
    assert api.get(path, params={"project_id": str(uuid4())}).json()["items"] == []
    assert not api.get("/api/v1/items?limit=1&classification=Gear").json()["has_more"]
    assert not api.get("/api/v1/items?classification=Secret").json()["items"]
    assert api.get("/api/v1/items?lifecycle_state=draft").status_code == 422
    assert api.get("/api/v1/items", params={"property_name": "a" * 201}).status_code == 422
    _login(api, "admin")
    assert api.get(path, params={"q": "secret"}).json()["items"] == [{"classification": "Secret"}]


def test_unreadable_material_number_not_disclosed(backend):
    stock = _stock(backend)
    part = create_item(backend)
    editor = backend.users["editor"]
    desc = DescriptionService(backend.database, backend.authorization, backend.revisions)
    rid = part.current_revision_id
    desc.save(editor, rid, "", stock.current_revision_id, desc.read(editor, rid)["token"])
    with backend.database.transaction() as c:
        c.execute("DELETE FROM project_items WHERE item_id=?", (stock.id,))
    catalog = CatalogService(backend.database, backend.authorization)
    page = catalog.search_items(editor, material=stock.number)
    assert not page["items"] and not page["has_more"]
    assert catalog.search_items(editor)["items"][0]["material_number"] == ""
    assert catalog.search_items(editor, material="carbon")["items"] == []


def test_material_matches_purchasing_specification(backend):
    bolt = backend.items.create_item(
        kind=ItemKind.PART,
        number_series="S",
        name="Bolt",
        description="",
        created_by=backend.users["editor"].id,
        standard_specification={
            "geometry": {"Type": "ISO4017", "Diameter": "M8", "Length": "25"},
            "material": "steel",
            "grade": "8.8",
            "finish": "zinc",
        },
    )
    catalog = CatalogService(backend.database, backend.authorization)
    (row,) = catalog.search_items(backend.users["viewer"], material="Steel")["items"]
    assert row["id"] == bolt.id and row["material_description"] == "steel"
    assert catalog.search_items(backend.users["viewer"], material="zinc")["items"] == []


def test_classification_is_a_concurrent_patch_of_engineering_properties(backend, properties, api):
    item = create_item(backend)
    rid = item.current_revision_id
    path = f"/api/v1/revisions/{rid}/classification"
    editor = backend.users["editor"]
    existing = {"attributes": {"serial": 2**60 + 1}, "description": "Frozen metadata"}
    properties.save_properties(editor, rid, existing, token({}))
    properties.replace(
        editor, rid, [], properties.read(editor, rid)["token"], "not_applicable", "No stock"
    )
    _login(api, "viewer")
    record = api.get(path).json()
    assert record == {"classification": "", "token": token(existing)}
    change = {"classification": "  Shaft  ", "expected_token": record["token"]}
    assert api.put(path, json=change).status_code == 403
    _login(api, "editor2")
    assert api.put(path, json=change).status_code == 409
    _login(api, "editor")
    assert api.put(path, json=change | {"classification": "x" * 201}).status_code == 422
    saved = api.put(path, json=change).json()
    assert saved["classification"] == "Shaft" and saved["token"] != record["token"]
    assert properties.specification(editor, rid)["specification"] == existing | {
        "classification": "Shaft"
    }
    assert properties.read(editor, rid)["readiness"] == "unreviewed"
    assert api.put(path, json=change).status_code == 409
    cleared = api.put(path, json={"classification": "", "expected_token": saved["token"]}).json()
    assert cleared == record and properties.specification(editor, rid)["specification"] == existing
    properties.save_properties(editor, rid, {"attributes": {"changed": True}}, record["token"])
    assert api.put(path, json=change).status_code == 409
    _release(backend, item)
    assert (
        api.put(path, json=change | {"expected_token": api.get(path).json()["token"]}).status_code
        == 409
    )
    with pytest.raises(Conflict, match="raw materials"):
        properties.save_classification(
            editor, _stock(backend).current_revision_id, "Steel", token({})
        )
