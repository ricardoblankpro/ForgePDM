from uuid import uuid4

import pytest
from conftest import TEST_PASSWORD, create_item
from fastapi.testclient import TestClient

from forgepdm.application import delegation
from forgepdm.main import create_app


def headers(token):
    return {"Authorization": "Bearer " + token}


@pytest.fixture
def api(backend):
    with TestClient(
        create_app(backend.database.path), base_url="http://testserver/api/v1/"
    ) as client:
        yield client


def grant(api, backend, scope="read", profile="editor"):
    session = backend.auth.login(profile, TEST_PASSWORD)[0]
    owner = headers(session)
    res = api.post("agent-credentials", headers=owner, json={"name": "Reviewer", "scope": scope})
    assert res.status_code == 201, res.text
    assert res.headers["cache-control"] == "no-store"
    return owner, res.json(), headers(res.json()["token"])


def test_agent_scope(api, backend):
    owner, g, h = grant(api, backend)
    rid = create_item(backend).current_revision_id
    for path in ("items", "change-orders", "change-requests", f"revisions/{rid}/evidence"):
        r = api.get(path, headers=h)
        assert r.status_code == 200, (path, r.text)
    for path in ("auth/me", "agent-credentials", "projects"):
        assert api.get(path, headers=h).status_code == 403
    for path in (
        "items",
        "change-orders",
        "agent-credentials",
        "auth/logout",
        f"revisions/{rid}/checkout",
    ):
        assert api.post(path, headers=h, json={}).status_code == 403
    assert g["token"] not in api.get("agent-credentials", headers=owner).text
    other = grant(api, backend, profile="viewer")[0]
    path = "agent-credentials/" + g["id"]
    assert api.delete(path, headers=other).status_code == 404
    assert api.delete(path, headers=owner).status_code == 204
    assert api.get("items", headers=h).status_code == 401
    assert api.get("items", headers=owner).status_code == 200
    assert delegation.ALLOWED <= set(api.app.openapi()["paths"])


@pytest.mark.parametrize("reason", ["logout", "expire", "password"])
def test_invalidated(api, backend, reason):
    owner, g, h = grant(api, backend)
    if reason == "logout":
        assert api.post("auth/logout", headers=owner).status_code == 204
    else:
        with backend.database.transaction() as c:
            if reason == "expire":
                c.execute("UPDATE agent_credentials SET expires_at='2000-01-01'")
            else:
                c.execute("UPDATE users SET must_change_password=1 WHERE username='editor'")
    assert api.get("items", headers=h).status_code == 401


@pytest.mark.parametrize("kind", ["ECR", "ECO"])
def test_agent_draft(api, backend, kind):
    item = create_item(backend)
    rid = item.current_revision_id
    owner, g, h = grant(api, backend, "draft")
    path = f"revisions/{rid}/evidence"
    evidence = api.get(path, headers=h).json()
    assert evidence["evidence_token"] == api.get(path, headers=h).json()["evidence_token"]
    assert evidence["preflight"] == api.get(f"revisions/{rid}/release-preflight", headers=h).json()
    payload = dict(
        operation_id=str(uuid4()),
        project_id=backend.project_id,
        revision_id=rid,
        evidence_token=evidence["evidence_token"],
        kind=kind,
        title="Check clearance",
        description="Check the required envelope.",
    )

    def send(auth=h, **kw):
        return api.post("agent-proposals", json={**payload, **kw}, headers=auth)

    assert send(owner).status_code == 401
    assert send(grant(api, backend)[2]).status_code == 403
    assert send(project_id=str(uuid4())).status_code == 404
    assert send(require_pdf=True).status_code == 409
    assert send(state="released").status_code == 422
    r = send()
    assert r.status_code == 201, r.text
    record = r.json()
    assert record["state"] == "draft" and record["kind"] == kind
    assert g["id"] in record["history"][-1]["reason"]
    assert send().json()["id"] == record["id"]
    assert send(title="Changed").status_code == 409
    assert api.post(f"change-orders/{record['id']}/submit", headers=h, json={}).status_code == 403
    with backend.database.transaction() as c:
        c.execute("UPDATE item_revisions SET change_note='changed' WHERE id=?", (rid,))
    assert send(operation_id=str(uuid4())).status_code == 409
    assert send().json()["id"] == record["id"]
    with backend.database.connection() as c:
        assert c.execute("SELECT COUNT(*) FROM engineering_changes").fetchone()[0] == 1


def test_evidence_hidden_and_direct_lines(api, backend):
    from decimal import Decimal

    from forgepdm.domain.entities import ItemKind

    hidden = backend.items.create_item(
        kind=ItemKind.PART, name="Hidden", description="", created_by=backend.users["admin"].id
    )
    h = grant(api, backend, profile="viewer")[2]
    assert api.get(f"revisions/{hidden.current_revision_id}/evidence", headers=h).status_code == 404
    part = create_item(backend)
    parent = create_item(backend, kind="assembly")
    backend.bom.replace_bom(
        backend.users["editor"],
        parent.current_revision_id,
        [
            {
                "component_revision_id": part.current_revision_id,
                "quantity": Decimal("2.5"),
                "position": 1,
            }
        ],
    )
    data = api.get(f"revisions/{parent.current_revision_id}/evidence", headers=h).json()
    assert data["bom"][0]["component_revision_id"] == part.current_revision_id
    assert data["bom"][0]["quantity"] == "2.5"
