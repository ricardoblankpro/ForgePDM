"""Native frame → managed requirements → scoped engineering change draft."""

import os
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

import pytest
from conftest import TEST_PASSWORD, create_item
from fastapi.testclient import TestClient

from forgepdm.main import create_app


@pytest.fixture
def frame_model(tmp_path, monkeypatch):
    if not os.getenv("FRAME_PILOT_FREECAD"):
        pytest.skip("requires isolated FreeCAD")
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]))
    from tools.forgecore_pilot.handoff import verify_source
    from tools.frame_pilot import pilot

    folder = tmp_path / "native"
    pilot.run(
        pilot.read_json(pilot.HERE / "variant.json"),
        folder,
        Path(os.environ["FRAME_PILOT_FREECAD"]),
        pilot.read_json(pilot.HERE / "mapping.json"),
    )
    result = verify_source(folder)
    return (
        result,
        (folder / "frame.FCStd").read_bytes(),
        pilot.read_json(folder / "inspection.json")["objects"],
    )


@pytest.fixture
def api(backend, monkeypatch):
    with monkeypatch.context() as patch:
        patch.setenv("FORGEPDM_FILE_ROOT", str(backend.storage.root))
        app = create_app(backend.database.path)
    with TestClient(app, base_url="http://testserver/api/v1/") as client:
        yield client


def test_managed_frame_to_scoped_draft(frame_model, api, backend):
    result, model, objects = frame_model
    sha = result["manifest"]["sha256"]
    frame = result["frame"]
    session = backend.auth.login("editor", TEST_PASSWORD)[0]
    editor = {"Authorization": f"Bearer {session}"}
    rid = create_item(backend, name=frame["variant"]).current_revision_id
    checkout = backend.revisions.current_checkout(backend.users["editor"], rid)
    token = dict(checkout_id=checkout.id, checkout_version=checkout.version)
    revision = f"revisions/{rid}"

    def upload():
        response = api.post(
            f"{revision}/datasets/fenced",
            headers=editor,
            data={
                "dataset_type": "native_cad",
                "expected_checkout_id": checkout.id,
                "expected_checkout_version": checkout.version,
            },
            files={"file": ("frame.FCStd", model, "application/octet-stream")},
        )
        assert response.status_code == 201, response.text
        dataset = response.json()
        [file] = dataset["files"]
        assert file["content_hash"] == sha["frame.FCStd"]
        assert api.get(f"files/{file['id']}", headers=editor).content == model
        return {"dataset_id": dataset["id"], "file_id": file["id"]}

    source = upload()
    for axis, name in enumerate(("length", "width", "height")):
        spec = frame["requirements"][name]
        url = f"{revision}/requirements/{name.upper()}"
        response = api.put(
            url,
            headers=editor,
            json=dict(
                **token,
                expected_version=0,
                kind="length",
                unit="mm",
                nominal=str(spec["target_mm"]),
                source=f"{spec['id']} plan SHA-256 {sha['plan.json']}",
                rationale="Check the generated model against the requested dimensions",
                method="measurement",
            ),
        )
        assert response.status_code == 201, response.text
        # Derive the overall envelope from the reopened native geometry.
        lower = min(Decimal(str(member["start_mm"][axis])) for member in objects.values())
        upper = max(
            Decimal(str(member["start_mm"][axis])) + Decimal(str(member["size_mm"][axis]))
            for member in objects.values()
        )
        verified = api.post(
            url + "/verifications",
            headers=editor,
            json=dict(
                **token,
                **source,
                requirement_id=response.json()["id"],
                expected_sequence=0,
                unit="mm",
                observed=str(upper - lower),
                evidence=f"CAD bounds SHA-256 {sha['inspection.json']}",
            ),
        )
        assert verified.status_code == 201, verified.text
        assert verified.json()["result"] == "pass"

    grant = api.post(
        "agent-credentials", headers=editor, json={"name": "Frame reviewer", "scope": "draft"}
    )
    assert grant.status_code == 201
    agent = {"Authorization": "Bearer " + grant.json()["token"]}
    evidence = api.get(f"{revision}/evidence", headers=agent).json()
    assert evidence["cad"]["content_hash"] == sha["frame.FCStd"]
    assert len(evidence["requirements"]) == 3
    for requirement in evidence["requirements"]:
        assert requirement["status"] == "pass"
        [pin] = requirement["verifications"]
        assert pin["content_hash"] == sha["frame.FCStd"]
        for key, value in source.items():
            assert evidence["cad"][key] == pin[key] == value

    proposal = dict(
        operation_id=str(uuid4()),
        project_id=backend.project_id,
        revision_id=rid,
        evidence_token=evidence["evidence_token"],
        kind="ECR",
        title="Review the generated frame envelope",
        description=f"Check dimensional assumptions for the model {sha['frame.FCStd']}.",
    )
    created = api.post("agent-proposals", headers=agent, json=proposal)
    assert created.status_code == 201, created.text
    assert created.json()["state"] == "draft" and created.json()["kind"] == "ECR"
    assert evidence["evidence_token"] in created.json()["history"][-1]["reason"]

    # The same bytes in a new dataset must not inherit prior measurements.
    latest = upload()
    assert source != latest
    refreshed = api.get(f"{revision}/evidence", headers=agent).json()
    assert refreshed["cad"]["content_hash"] == sha["frame.FCStd"]
    assert refreshed["cad"]["file_id"] == latest["file_id"]
    assert refreshed["evidence_token"] != evidence["evidence_token"]
    assert [r["status"] for r in refreshed["requirements"]] == ["stale"] * 3
    rejected = api.post(
        "agent-proposals", headers=agent, json={**proposal, "operation_id": str(uuid4())}
    )
    assert rejected.status_code == 409 and "Evidence changed" in rejected.text
    assert (
        api.post("agent-proposals", headers=agent, json=proposal).json()["id"]
        == created.json()["id"]
    )
