from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from types import SimpleNamespace
from uuid import uuid4

import pytest
from conftest import create_item
from fastapi.testclient import TestClient

from forgepdm.api.v1.routes import current_user
from forgepdm.domain.entities import DatasetType, LifecycleState
from forgepdm.main import create_app


@pytest.fixture
def case(backend, monkeypatch):
    b = backend
    monkeypatch.setenv("FORGEPDM_FILE_ROOT", str(b.storage.root))
    app = create_app(b.database.path)
    rid = create_item(b).current_revision_id
    lease = b.revisions.current_checkout(b.users["editor"], rid)
    token = dict(checkout_id=lease.id, checkout_version=lease.version)
    spec = dict(
        **token,
        expected_version=0,
        kind="length",
        unit="mm",
        minimum="8.01",
        maximum="8.02",
        source="Drawing D1",
        rationale="Clearance",
        method="inspection",
    )
    path = f"/api/v1/revisions/{rid}/requirements"
    ctx = SimpleNamespace(
        rid=rid, path=path, url=path + "/BORE", spec=spec, token=token, who="editor"
    )
    with TestClient(app) as client:
        ctx.client = client
        assert client.get(path).status_code == 401
        app.dependency_overrides[current_user] = lambda: b.users[ctx.who]
        yield ctx


def upload(b, rid, content):
    dataset, file = b.datasets.attach_file(
        user=b.users["editor"],
        revision_id=rid,
        dataset_type=DatasetType.NATIVE_CAD,
        dataset_name="Model",
        filename="part.FCStd",
        media_type="application/octet-stream",
        source=BytesIO(content),
    )
    return {"dataset_id": dataset.id, "file_id": file.id}


def test_versioned_limits_and_exact_measurement_history(case, backend):
    f = case
    api = f.client
    rid = f.rid
    spec_id = api.put(f.url, json=f.spec).json()["id"]
    assert api.put(f.url, json=f.spec).status_code == 409
    url = f.url + "/verifications"
    source = upload(backend, rid, b"original")
    payload = dict(
        **f.token,
        **source,
        requirement_id=spec_id,
        expected_sequence=0,
        observed="8.020000000001",
        unit="mm",
        evidence="Inspection 1",
    )
    assert api.post(url, json={**payload, "unit": "cm"}).status_code == 422
    assert api.post(url, json={**payload, "result": "pass"}).status_code == 422
    assert api.post(url, json={**payload, "file_id": str(uuid4())}).status_code == 409
    assert api.post(url, json=payload).json()["result"] == "fail"
    assert api.post(url, json=payload).status_code == 409
    payload.update(expected_sequence=1, observed="8.020", evidence="Inspection 2")
    assert api.post(url, json=payload).json()["result"] == "pass"
    f.who = "viewer"
    r = api.get(f.path)
    assert r.headers["cache-control"] == "no-store"
    assert r.json()["source"] == source
    current = r.json()["requirements"][0]
    assert current["status"] == "pass"
    first, last = current["verifications"]
    assert first["result"] == "fail" and last["file_id"] == source["file_id"]
    assert first["content_hash"] == last["content_hash"]
    f.who = "editor"
    newer = upload(backend, rid, b"second")
    assert api.get(f.path).json()["requirements"][0]["status"] == "stale"
    payload.update(expected_sequence=2)
    assert api.post(url, json=payload).status_code == 409
    assert (
        api.put(f.url, json={**f.spec, "expected_version": 1, "minimum": "8"}).json()["version"]
        == 2
    )
    assert api.post(url, json={**payload, **newer}).status_code == 409
    assert [r["status"] for r in api.get(f.path).json()["requirements"]] == ["unverified"]
    assert [r["status"] for r in api.get(f.path + "?history=true").json()["requirements"]] == [
        "stale",
        "unverified",
    ]
    with backend.database.connection() as c:
        assert (
            c.execute(
                "SELECT count(*) FROM audit_events WHERE event_type LIKE 'requirement.%' AND entity_id=?",
                (rid,),
            ).fetchone()[0]
            == 4
        )


def test_units_limits_and_exact_nominal(case, backend):
    f = case
    for errors in (
        {"minimum": None, "maximum": None},
        {"minimum": "8.03"},
        {"nominal": "9"},
        {"unit": "kg"},
        {"source": " "},
        {"minimum": "NaN"},
        {"minimum": "1e-2"},
        {"maximum": 8.2},
        {"expected_version": True},
    ):
        assert f.client.put(f.url, json={**f.spec, **errors}).status_code == 422
    spec = {**f.spec, "nominal": "3", "minimum": None, "maximum": None}
    spec_id = f.client.put(f.url, json=spec).json()["id"]
    data = dict(
        **f.token,
        **upload(backend, f.rid, b"original"),
        requirement_id=spec_id,
        expected_sequence=0,
        observed="3.000",
        unit="mm",
        evidence="Measurement",
    )
    assert f.client.post(f.url + "/verifications", json=data).json()["result"] == "pass"
    data.update(observed="3.001", expected_sequence=1)
    assert f.client.post(f.url + "/verifications", json=data).json()["result"] == "fail"


def test_restrict_edits_and_reads(case, backend):
    f = case
    f.who = "viewer"
    assert f.client.put(f.url, json=f.spec).status_code == 404
    with backend.database.transaction() as c:
        c.execute(
            "DELETE FROM project_memberships WHERE user_id=? AND project_id=?",
            (backend.users["viewer"].id, backend.project_id),
        )
    assert f.client.get(f.path).status_code == 404
    f.who = "editor2"
    assert f.client.put(f.url, json=f.spec).status_code == 409
    f.who = "editor"
    assert (
        f.client.put(
            f.url, json={**f.spec, "checkout_version": f.spec["checkout_version"] + 1}
        ).status_code
        == 409
    )
    editor = backend.users["editor"]
    backend.revisions.check_in(editor, f.rid, "Ready")
    assert f.client.put(f.url, json=f.spec).status_code == 409
    backend.revisions.transition_lifecycle(editor, f.rid, LifecycleState.RELEASED)
    assert f.client.put(f.url, json=f.spec).status_code == 409
    assert f.client.get(f.path).json()["requirements"] == []


def test_concurrent_updates_have_one_winner(case):
    def put(_):
        return case.client.put(case.url, json=case.spec).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(put, range(2))) == [201, 409]
