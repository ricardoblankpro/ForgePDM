from decimal import Decimal
from types import SimpleNamespace as NS
from uuid import uuid4

import pytest
from conftest import create_item
from fastapi.testclient import TestClient

from forgepdm.api.v1.routes import current_user
from forgepdm.domain.entities import Conflict, LifecycleState
from forgepdm.main import create_app


def uuid():
    return str(uuid4())


@pytest.fixture
def flow(backend, monkeypatch):
    b = backend
    monkeypatch.setenv("FORGEPDM_FILE_ROOT", str(b.storage.root))
    app = create_app(b.database.path)
    ctx = NS(b=b, app=app, who="admin")
    app.dependency_overrides[current_user] = lambda: b.users[ctx.who]
    with TestClient(app, base_url="http://testserver/api/v1/") as client:
        ctx.api = client

        def make(
            kind="ECO", sources=(), template="individual", reviewers=(), requests=(), **details
        ):
            response = client.post(
                "change-orders" if kind == "ECO" else "change-requests",
                json=dict(
                    operation_id=uuid(),
                    project_id=b.project_id,
                    engineer_id=b.users["editor"].id,
                    title="Hole correction",
                    revision_ids=list(sources),
                    request_ids=list(requests),
                    details=dict(
                        description="Clearance",
                        cut_in="immediate",
                        template=template,
                        reviewers=[b.users[r].id for r in reviewers],
                        **details,
                    ),
                ),
            )
            assert response.status_code == 201, response.text
            return response.json()

        ctx.make = make
        yield ctx


def post(f, o, command, status=200, **body):
    action = command
    prefix = "change-orders" if o["kind"] == "ECO" else "change-requests"
    if action not in ("objects", "attachments", "submit", "release", "authorize"):
        body["decision"] = action
        action = "decisions"
    body.setdefault("operation_id", uuid())
    body.setdefault("reason", "Documented decision")
    r = f.api.post(f"{prefix}/{o['id']}/{action}", json=dict(version=o["version"], **body))
    assert r.status_code == status, r.text
    if status == 200:
        o.update(r.json())


def released(b):
    item = create_item(b)
    r = item.current_revision_id
    b.revisions.check_in(b.users["editor"], r, "Done")
    b.revisions.transition_lifecycle(b.users["editor"], r, LifecycleState.RELEASED)
    return item


def introduce(f, o, item):
    post(f, o, "objects", action="introduce", result_id=item.current_revision_id, stock="use")


def test_controlled_change_and_rework(flow):
    f = flow
    b = f.b
    source = released(b)
    rid = source.current_revision_id
    r = f.api.put(f"projects/{b.project_id}/change-policy", json={"version": 0, "controlled": True})
    assert r.status_code == 200
    with pytest.raises(Conflict):
        b.revisions.create_next_revision(b.users["editor"], source.id, "bypass")
    e = f.make("ECR", [rid])
    for action in ["submit", "review", "defer", "reopen", "review", "accept"]:
        post(f, e, action)
    o = f.make("ECO", [rid], "engineering_manufacturing", ["editor2", "viewer"], [e["id"]])
    post(f, o, "objects", source_id=rid, action="revise", stock="use")
    post(f, o, "authorize")
    f.who = "editor"
    payload = dict(
        operation_id=uuid(),
        expected_source_revision_id=rid,
        change_note="Fix",
        change_order_id=o["id"],
    )
    path = f"items/{source.id}/revisions/recoverable"
    r = f.api.post(path, json=payload)
    assert r.status_code == 201, r.text
    assert f.api.post(path, json=payload).json() == r.json()
    assert f.api.post(path, json={**payload, "change_order_id": None}).status_code == 409
    new = r.json()["id"]
    o = f.api.get("change-orders/" + o["id"]).json()
    assert o["objects"][0]["result_id"] == new
    post(f, o, "submit", 409)
    b.revisions.check_in(b.users["editor"], new, "Ready")
    with pytest.raises(Conflict):
        b.revisions.transition_lifecycle(b.users["admin"], new, LifecycleState.RELEASED)
    post(f, o, "submit")
    post(f, o, "approve", 404)
    f.who = "editor2"
    post(f, o, "rework")
    f.who = "editor"
    post(f, o, "submit")
    f.who = "editor2"
    post(f, o, "approve")
    assert o["state"] == "in_review"
    f.who = "viewer"
    post(f, o, "approve")
    assert o["state"] == "approved"
    post(f, o, "release", 404)
    f.who = "admin"
    old = dict(o)
    key = uuid()
    post(f, o, "release", operation_id=key)
    post(f, old, "release", operation_id=key)
    assert o == old and o["state"] == "released"
    assert f.api.get("change-requests/" + e["id"]).json()["state"] == "implemented"
    assert f.api.get(f"change-orders/{o['id']}/notice?format=pdf").content.startswith(b"%PDF")
    assert f.api.get(f"revisions/{new}/changes").json()["items"][0]["number"] == o["number"]


def test_atomic_rollback_and_new_results(flow, monkeypatch):
    f = flow
    b = f.b
    editor = b.users["editor"]
    child = create_item(b)
    parent = create_item(b, kind="assembly")
    b.bom.replace_bom(
        editor,
        parent.current_revision_id,
        [dict(component_revision_id=child.current_revision_id, quantity=Decimal(2), position=1)],
    )
    o = f.make()
    for item in [parent, child]:
        b.revisions.check_in(editor, item.current_revision_id, "Ready")
        introduce(f, o, item)
    post(f, o, "authorize")
    f.who = "editor"
    post(f, o, "submit")
    post(f, o, "approve")
    service = f.app.state.revision_service
    original = service._transition_in
    seen = []

    def fail(c, u, rid, state):
        seen.append(rid)
        if rid == parent.current_revision_id:
            raise Conflict("forced failure")
        original(c, u, rid, state)

    monkeypatch.setattr(service, "_transition_in", fail)
    post(f, o, "release", 409)
    assert seen == [child.current_revision_id, parent.current_revision_id]
    assert (
        f.api.get("revisions/" + child.current_revision_id).json()["lifecycle_state"] == "working"
    )
    monkeypatch.setattr(service, "_transition_in", original)
    post(f, o, "release")
    assert o["state"] == "released"


def test_concurrent_and_stale(flow):
    f = flow
    b = f.b
    part = create_item(b)
    rid = part.current_revision_id
    o = f.make()
    before = dict(o)
    introduce(f, o, part)
    post(f, before, "authorize", 409)
    post(f, o, "authorize")
    f.who = "editor"
    b.revisions.check_in(b.users["editor"], rid, "before")
    post(f, o, "submit")
    post(f, o, "approve")
    b.revisions.acquire_checkout(b.users["editor"], rid)
    b.revisions.check_in(b.users["editor"], rid, "after")
    post(f, o, "release")
    assert o["state"] == "in_work" and o["history"][-1]["action"] == "invalidated"
    assert o["approvals"][0]["decision"] == "approve"


def test_rejection_privacy_and_attachments(flow):
    f = flow
    o = f.make("ECR")
    post(f, o, "attachments", filename="note.txt", content="YWJj")
    path = "changes/" + o["id"] + "/attachments/" + o["attachments"][0]["id"]
    assert f.api.get(path).content == b"abc"
    for action in ["submit", "review", "reject"]:
        post(f, o, action)
    assert o["history"][-1]["reason"] and o["history"][-1]["occurred_at"]
    with f.b.database.transaction() as c:
        c.execute("DELETE FROM project_memberships WHERE user_id=?", (f.b.users["viewer"].id,))
    f.who = "viewer"
    assert f.api.get(path).status_code == 404
    assert f.api.get("change-requests").json()["items"] == []


def test_shared_policy_and_independent_review(flow):
    f, b = flow, flow.b
    item = released(b)
    rid = item.current_revision_id
    o = f.make("ECO", [rid], "engineering", ["editor"])
    shared = uuid()
    with b.database.transaction() as c:
        c.execute(
            "INSERT INTO projects(id,project_number,name,archived,created_at) VALUES(?,?,?,0,CURRENT_TIMESTAMP)",
            (shared, "PRJ-SHARED", "Shared"),
        )
    path = f"projects/{shared}/change-policy"
    assert f.api.put(path, json={"version": 0, "controlled": True}).status_code == 200
    with b.database.transaction() as c:
        c.execute(
            "INSERT INTO project_items(project_id,item_id,added_at) VALUES (?,?,CURRENT_TIMESTAMP)",
            (shared, item.id),
        )
    o = f.api.get("change-orders/" + o["id"]).json()
    assert o["controlled"]
    assert f.api.get(f"revisions/{rid}/changes").json()["controlled"]
    with pytest.raises(Conflict):
        b.revisions.create_next_revision(b.users["editor"], item.id, "bypass")
    assert f.api.put(path, json={"version": 1, "controlled": False}).status_code == 200
    post(f, o, "objects", action="revise", source_id=rid, stock="use")
    assert o["controlled"]
    post(f, o, "authorize")
    f.who = "editor"
    new = b.revisions.create_next_revision(
        b.users["editor"], item.id, "Fix", change_order_id=o["id"]
    )[0]
    b.revisions.check_in(b.users["editor"], new.id, "Ready")
    o = f.api.get("change-orders/" + o["id"]).json()
    assert f.api.get(f"revisions/{new.id}/changes").json()["release_via_order"]
    post(f, o, "submit", 409)


def test_multilevel_impact_and_restricted_parent(flow):
    f, b = flow, flow.b
    editor = b.users["editor"]
    child = released(b)
    parent = create_item(b, kind="assembly")
    top = create_item(b, kind="assembly")
    for assembly, component in [(parent, child), (top, parent)]:
        b.bom.replace_bom(
            editor,
            assembly.current_revision_id,
            [
                dict(
                    component_revision_id=component.current_revision_id,
                    quantity=Decimal(2),
                    position=1,
                )
            ],
        )
    path = f"revisions/{child.current_revision_id}/impact"
    graph = f.api.get(path).json()
    assert graph["complete"] and [len(p) for p in graph["paths"]] == [1, 2]
    assert graph["paths"][-1][-1]["parent_revision_id"] == top.current_revision_id
    with b.database.transaction() as c:
        c.execute("DELETE FROM project_items WHERE item_id=?", (top.id,))
    f.who = "viewer"
    graph = f.api.get(path).json()
    assert not graph["complete"] and len(graph["paths"]) == 1
    assert top.current_revision_id not in str(graph)


def test_standard_draft_does_not_prevent_ordinary_revision(flow):
    f, b = flow, flow.b
    item = released(b)
    f.make("ECO", [item.current_revision_id])
    assert b.revisions.create_next_revision(b.users["editor"], item.id, "Ordinary")[0].label == "B"


def test_exact_replacement_and_explicit_obsolescence(flow):
    f, b = flow, flow.b
    old = released(b).current_revision_id
    replacement = released(b).current_revision_id
    retired = released(b).current_revision_id
    o = f.make()
    post(f, o, "objects", 409, action="replace", source_id=old)
    post(
        f, o, "objects", action="replace", source_id=old, replacement_id=replacement, stock="rework"
    )
    assert o["objects"][0]["replacement"]["id"] == replacement
    post(f, o, "objects", action="obsolete", source_id=retired, stock="scrap")
    post(f, o, "authorize")
    f.who = "editor"
    for action in ("submit", "approve", "release"):
        post(f, o, action)
    assert f.api.get("revisions/" + old).json()["lifecycle_state"] == "released"
    assert f.api.get("revisions/" + retired).json()["lifecycle_state"] == "obsolete"


def test_cad_only_paths_follow_matching_historical_pins(flow):
    from test_manifests import edge, service, upload

    b = flow.b
    editor = b.users["editor"]
    child, cd, cf = upload(b)
    parent, pd, pf = upload(b)
    service(b).attach(editor, pd.id, pf.id, [edge(child, cd, cf)])
    _, new_d, new_f = upload(b, parent)
    service(b).attach(editor, new_d.id, new_f.id, [])
    top, td, tf = upload(b)
    service(b).attach(editor, td.id, tf.id, [edge(parent, pd, pf)])
    _, other_d, other_f = upload(b)
    service(b).attach(editor, other_d.id, other_f.id, [edge(parent, new_d, new_f)])
    report = flow.api.get(f"revisions/{child.current_revision_id}/impact").json()
    assert report["complete"] and len(report["paths"]) == 2
    first, second = report["paths"][1]
    assert first["kind"] == second["kind"] == "cad"
    assert first["target_file_id"] == cf.id
    assert first["source_file_id"] == second["target_file_id"] == pf.id
    assert second["parent_revision_id"] == top.current_revision_id
    assert new_f.id not in str(report)
