"""Published assembly duplication, including actor-scoped retry and rollback."""

import pytest
from conftest import TEST_PASSWORD, create_item
from fastapi.testclient import TestClient
from test_manifests import edge, service, upload

from forgepdm.main import create_app


@pytest.fixture
def assembly(backend, monkeypatch):
    b = backend
    monkeypatch.setenv("FORGEPDM_FILE_ROOT", str(b.storage.root))
    editor = b.users["editor"]
    root, ds, file = upload(b, create_item(b, kind="assembly"))
    first, second = upload(b), upload(b)
    for _, child, record in (first, second):
        service(b).attach(editor, child.id, record.id, [])
    refs = [edge(*first, "A"), edge(*first, "B"), edge(*second, "C")]
    service(b).attach(editor, ds.id, file.id, refs)
    rid = root.current_revision_id
    b.bom.replace_bom(
        editor,
        rid,
        [
            dict(component_revision_id=x[0].current_revision_id, quantity=q, position=p)
            for x, q, p in [(first, "2", 10), (second, "1", 20)]
        ],
    )
    with TestClient(create_app(b.database.path)) as client:

        def login(actor):
            response = client.post(
                "/api/v1/auth/login", json=dict(username=actor, password=TEST_PASSWORD)
            )
            client.headers["Authorization"] = "Bearer " + response.json()["access_token"]

        login("editor")
        yield client, login, f"/api/v1/revisions/{rid}/save-as", rid, ds.id, refs


def test_copy_repeated_leaf_preserves_shared_occurrences_bom_and_source(backend, assembly):
    client, login, url, rid, ds, refs = assembly
    b = backend
    actor = b.users["editor"]
    part = refs[0]["target_revision_id"]
    body = dict(name="New assembly", duplicate_revision_ids=[part])
    plan = client.post(url + "/preview", json=body).json()
    assert plan["rows"][0]["target_number"] == "A000002"
    assert [r["target_number"] for r in plan["rows"] if r["revision_id"] == part] == ["P000003"]
    body["plan_id"] = plan["plan_id"]
    login("editor2")
    assert client.post(url, json=body).status_code == 409
    login("editor")
    result = client.post(url, json=body).json()
    assert result["number"] == "A000002"
    assert client.post(url, json=body).json() == result
    assert client.post(url, json=dict(body, name="Changed")).status_code == 409
    copied = service(b).get(actor, result["dataset_id"])["references"]
    new = copied[0]["target_revision_id"]
    for field in ("target_revision_id", "target_dataset_id", "target_file_id"):
        assert copied[0][field] == copied[1][field] != refs[0][field]
    assert copied[2] == refs[2]
    assert service(b).get(actor, ds)["references"] == refs
    for root, component in [(rid, part), (result["revision_id"], new)]:
        assert [
            (r["component_revision_id"], r["position"], r["quantity"])
            for r in b.bom.get_bom(actor, root)
        ] == [(component, 10, "2"), (refs[2]["target_revision_id"], 20, "1")]
    for key in (new, result["revision_id"]):
        assert b.revisions.current_checkout(actor, key) is None
    assert b.revisions.current_checkout(actor, rid) is not None


def test_permissions_stale_numbers_and_unrelated_child(backend, assembly):
    client, login, url, rid, ds, refs = assembly
    login("viewer")
    assert client.post(url + "/preview", json={}).status_code == 404
    login("editor")
    plan = client.post(url + "/preview", json={}).json()
    create_item(backend, kind="assembly")
    assert client.post(url, json=dict(plan_id=plan["plan_id"])).status_code == 409
    other = create_item(backend)
    assert (
        client.post(
            url + "/preview", json=dict(duplicate_revision_ids=[other.current_revision_id])
        ).status_code
        == 409
    )
    with backend.database.transaction() as c:
        c.execute(
            "DELETE FROM project_memberships WHERE user_id=? AND project_id=?",
            (backend.users["editor"].id, backend.project_id),
        )
    assert client.post(url, json=dict(plan_id=plan["plan_id"])).status_code == 404


def test_failed_integrity_rolls_back_allocation_and_retry(backend, assembly, monkeypatch):
    from forgepdm.infrastructure.storage import BlobIntegrityError

    client, login, url, rid, ds, refs = assembly
    body = dict(duplicate_revision_ids=[refs[0]["target_revision_id"]])
    plan = client.post(url + "/preview", json=body).json()
    calls = []

    def fail_second(*args):
        calls.append(args)
        if len(calls) == 2:
            raise BlobIntegrityError()

    with monkeypatch.context() as m:
        m.setattr(client.app.state.file_storage, "verify", fail_second)
        assert client.post(url, json=dict(body, plan_id=plan["plan_id"])).status_code == 409
    assert client.post(url + "/preview", json=body).json() == plan
    with backend.database.connection() as c:
        assert c.execute("SELECT count(*) FROM items").fetchone()[0] == 3
        assert c.execute("SELECT count(*) FROM assembly_copy_operations").fetchone()[0] == 0
    assert client.post(url, json=dict(body, plan_id=plan["plan_id"])).status_code == 200


def test_new_upload_blocks_duplication_but_preserves_reuse_pin(backend, assembly):
    client, _, url, _, _, refs = assembly
    part = refs[0]["target_revision_id"]
    body = dict(duplicate_revision_ids=[part])
    plan = client.post(url + "/preview", json=body).json()
    with backend.database.connection() as c:
        item_id = c.execute("SELECT item_id FROM item_revisions WHERE id=?", (part,)).fetchone()[0]
    upload(backend, backend.items.get_item(item_id)[0])
    assert client.post(url, json=dict(body, plan_id=plan["plan_id"])).status_code == 409
    preview = client.post(url + "/preview", json={}).json()
    row = next(row for row in preview["rows"] if row["revision_id"] == part)
    assert row["newer_upload"] and not row["can_duplicate"]
    copied = client.post(url, json={"plan_id": preview["plan_id"]}).json()
    assert service(backend).get(backend.users["editor"], copied["dataset_id"])["references"] == refs


def test_copy_rechecks_bom_and_classification(backend, assembly):
    client, _, url, rid, _, refs = assembly
    part = refs[0]["target_revision_id"]
    body = dict(duplicate_revision_ids=[part])

    def preview():
        return client.post(url + "/preview", json=body).json()["plan_id"]

    old = preview()
    backend.bom.replace_bom(backend.users["editor"], rid, [])
    assert client.post(url, json=dict(body, plan_id=old)).status_code == 409
    old = preview()
    path = f"/api/v1/revisions/{part}/classification"
    token = client.get(path).json()["token"]
    assert (
        client.put(path, json=dict(classification="Bracket", expected_token=token)).status_code
        == 200
    )
    assert client.post(url, json=dict(body, plan_id=old)).status_code == 409
    result = client.post(url, json=dict(body, plan_id=preview())).json()
    copied = service(backend).get(backend.users["editor"], result["dataset_id"])["references"][0][
        "target_revision_id"
    ]
    hits = client.get("/api/v1/items?classification=bracket").json()["items"]
    assert {row["current_revision_id"] for row in hits} == {part, copied}
