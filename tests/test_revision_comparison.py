"""Read-only comparisons use revision, BOM and file identities independently."""

from io import BytesIO

import pytest
from conftest import TEST_PASSWORD, create_item
from fastapi.testclient import TestClient
from test_drawings import PDF, bundle, drawing_case  # noqa: F401

from forgepdm.api.v1.comparison import router
from forgepdm.application.bom_reports import bom_report
from forgepdm.application.comparison import compare_revisions
from forgepdm.domain.entities import DatasetType, Forbidden, LifecycleState
from forgepdm.main import create_app


def upload(b, rid, content, kind=DatasetType.NATIVE_CAD):
    return b.datasets.attach_file(
        user=b.users["editor"],
        revision_id=rid,
        dataset_type=kind,
        dataset_name="Example",
        filename="model.FCStd" if kind == DatasetType.NATIVE_CAD else "readme.txt",
        source=BytesIO(content),
        media_type="application/octet-stream",
    )


def release(b, rid):
    editor = b.users["editor"]
    b.revisions.check_in(editor, rid)
    b.revisions.transition_lifecycle(editor, rid, LifecycleState.RELEASED)


def successor(b, item):
    release(b, item.current_revision_id)
    return b.revisions.create_next_revision(b.users["editor"], item.id, "Next revision")[0].id


def replace(b, rid, lines):
    b.bom.replace_bom(
        b.users["editor"],
        rid,
        [
            {"component_revision_id": child, "quantity": qty, "position": pos}
            for pos, child, qty in lines
        ],
    )


def compare(b, first, second, **kwargs):
    return compare_revisions(
        b.database, b.authorization, b.users["viewer"], first, second, **kwargs
    )


def test_revision_pair_compares_direct_bom_and_exact_files(backend):
    b = backend
    root = create_item(b, kind="assembly")
    first = root.current_revision_id
    part = create_item(b)
    quantity, same = [create_item(b).current_revision_id for _ in range(2)]
    release(b, quantity)
    release(b, same)
    next_part = successor(b, part)
    release(b, next_part)
    replace(b, first, [(1, quantity, "2"), (2, part.current_revision_id, "1"), (3, same, "1")])
    original, cad = upload(b, first, b"original")
    second = successor(b, root)
    replace(b, second, [(1, quantity, "5"), (2, next_part, "1"), (3, same, "1.00")])
    _, previous = upload(b, second, b"original")
    changed, latest = upload(b, second, b"changed")
    result = compare(b, first, second)
    assert [row["changes"] for row in result["bom"]] == [["quantity"], ["revision"], ["unchanged"]]
    assert result["bom"][1]["right"]["component_revision_id"] == next_part
    assert result["cad_status"] == "file_changed"
    for side, rid, dataset, file in [
        ("left", first, original, cad),
        ("right", second, changed, latest),
    ]:
        observation = result[side]
        assert observation["revision_id"] == rid
        assert observation["cad"]["dataset_id"] == dataset.id
        assert observation["cad"]["file_id"] == file.id
        assert observation["cad"]["content_hash"] == file.content_hash
        assert (
            observation["bom_token"]
            == bom_report(b.database, b.authorization, b.users["viewer"], rid)["token"]
        )
    selected = compare(b, first, second, other_file_id=previous.id)
    assert selected["cad_status"] == "unchanged"
    assert selected["right"]["cad"]["file_id"] == previous.id
    assert selected["bom"] == result["bom"]
    assert selected["right"]["bom_token"] == result["right"]["bom_token"]


def test_attachment_multiplicity_and_source_pinned_pdf(backend, drawing_case):  # noqa: F811
    b = backend
    service, first, intent, user = drawing_case
    publication = service.publish(user, first, intent, bundle([PDF]))
    for _ in range(2):
        upload(b, first, b"copy", DatasetType.DOCUMENT)
    release(b, first)
    with b.database.connection() as c:
        item_id = c.execute("SELECT item_id FROM item_revisions WHERE id=?", (first,)).fetchone()[0]
    second = b.revisions.create_next_revision(user, item_id, "Second drawing")[0].id
    upload(b, second, b"copy", DatasetType.DOCUMENT)
    upload(b, second, b"edit", DatasetType.DOCUMENT)
    result = compare(b, first, second)
    assert result["cad_status"] == "removed"
    assert result["left"]["bom_token"] is None
    docs = result["documents"]
    assert [row["status"] for row in docs] == ["unchanged", "removed", "removed", "added"]
    assert docs[2]["left"]["source_file_id"] == intent["source_file_id"]
    assert docs[2]["left"]["file_id"] == publication["pages"][0]["file_id"]


def test_split_rows_and_reordering_preserve_unambiguous_matches(backend):
    b = backend
    root = create_item(b, kind="assembly")
    first = root.current_revision_id
    one, two = [create_item(b).current_revision_id for _ in range(2)]
    release(b, one)
    release(b, two)
    replace(b, first, [(1, one, "2"), (2, one, "1"), (3, two, "3")])
    second = successor(b, root)
    replace(b, second, [(1, two, "3"), (2, one, "1"), (4, one, "2")])
    assert [r["changes"] for r in compare(b, first, second)["bom"]] == [
        ["position"],
        ["unchanged"],
        ["position"],
    ]
    replace(b, second, [(3, two, "3"), (4, one, "3")])
    assert [r["changes"] for r in compare(b, first, second)["bom"]] == [
        ["removed"],
        ["removed"],
        ["unchanged"],
        ["added"],
    ]
    with b.database.transaction() as c:
        c.execute(
            "DELETE FROM project_items WHERE item_id=(SELECT item_id FROM item_revisions WHERE id=?)",
            (one,),
        )
    with pytest.raises(Forbidden):
        compare(b, first, second)


def test_api_rejects_wrong_or_inaccessible_inputs(backend):
    b = backend
    part = create_item(b)
    first = part.current_revision_id
    _, file = upload(b, first, b"first")
    second = successor(b, part)
    unrelated = create_item(b)
    viewer = b.users["viewer"]
    app = create_app(b.database.path)
    app.include_router(router)
    with TestClient(app) as client:

        def read(left, right, **params):
            return client.get(
                f"/api/v1/revisions/{left}/compare", params={"other_revision_id": right, **params}
            )

        assert read(first, second).status_code == 401
        token = client.post(
            "/api/v1/auth/login", json={"username": viewer.username, "password": TEST_PASSWORD}
        ).json()["access_token"]
        client.headers.update({"Authorization": "Bearer " + token})
        response = read(first, second, file_id=file.id)
        assert response.json()["cad_status"] == "removed"
        assert response.headers["cache-control"] == "no-store"
        assert read(first, first).status_code == 409
        assert read(second, unrelated.current_revision_id).status_code == 409
        wrong = read(first, second, other_file_id=file.id)
        assert wrong.status_code == 404
        with b.database.transaction() as c:
            c.execute("DELETE FROM project_items WHERE item_id=?", (unrelated.id,))
        for left, right in [
            (unrelated.current_revision_id, first),
            (first, unrelated.current_revision_id),
        ]:
            response = read(left, right)
            assert response.status_code == 404
            assert response.json() == wrong.json()
