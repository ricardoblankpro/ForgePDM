"""Exact-source, immutable model previews and hostile GLB rejection."""

import importlib.util
from pathlib import Path

import pytest
from test_manifests import upload

from forgepdm.application.model_previews import ModelPreviewService, validate_glb
from forgepdm.domain.entities import Conflict, Forbidden

spec = importlib.util.spec_from_file_location(
    "preview_encoder",
    Path(__file__).parents[1] / "clients/freecad/freecad/forgepdm/model_preview.py",
)
encoder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(encoder)


def sample(rid=None, label="Triangle"):
    return encoder.encode(
        [
            (
                dict(path="Body", label=label, revision_id=rid),
                [(0, 0, 0), (10, 0, 0), (0, 10, 0)],
                [(0, 1, 2)],
                (0.5, 0.5, 0.5),
            )
        ]
    )


def test_immutable_source_and_authorization(backend):
    b = backend
    item, _, file = upload(b)
    service = ModelPreviewService(b.database, b.storage, b.authorization)
    raw, nodes = sample(item.current_revision_id)
    assert validate_glb(raw) == 1
    result = service.attach(b.users["editor"], file.id, file.content_hash, raw, nodes)
    assert result == service.attach(b.users["editor"], file.id, file.content_hash, raw, nodes)
    path, metadata = service.get(b.users["viewer"], file.id)
    assert path.read_bytes() == raw and metadata["nodes"][0]["item_number"] == item.number
    with pytest.raises(Forbidden):
        service.attach(b.users["viewer"], file.id, file.content_hash, raw, nodes)
    with pytest.raises(Conflict):
        service.attach(b.users["editor"], file.id, "0" * 64, raw, nodes)
    other, _ = sample(label="Different")
    with pytest.raises(Conflict):
        service.attach(b.users["editor"], file.id, file.content_hash, other, nodes)
    with b.database.transaction() as c:
        c.execute("DELETE FROM project_memberships WHERE user_id=?", (b.users["viewer"].id,))
    with pytest.raises(Forbidden):
        service.get(b.users["viewer"], file.id)


@pytest.mark.parametrize("raw", [b"", b"bad", b"glTF" + b"\0" * 100])
def test_invalid_glb(raw):
    with pytest.raises(ValueError):
        validate_glb(raw)


def test_reject_identity_outside_dependency_closure(backend):
    b = backend
    item, _, file = upload(b)
    other, _, _ = upload(b)
    raw, nodes = sample(other.current_revision_id)
    with pytest.raises(ValueError):
        ModelPreviewService(b.database, b.storage, b.authorization).attach(
            b.users["editor"], file.id, file.content_hash, raw, nodes
        )


def test_authenticated_multipart_api(backend, monkeypatch):
    from fastapi.testclient import TestClient

    from forgepdm.api.v1.routes import current_user
    from forgepdm.main import create_app

    b = backend
    item, _, file = upload(b)
    monkeypatch.setenv("FORGEPDM_FILE_ROOT", str(b.storage.root))
    app = create_app(b.database.path)
    raw, nodes = sample(item.current_revision_id)
    import json

    path = f"/api/v1/files/{file.id}/model-preview"
    with TestClient(app) as client:
        assert client.get(path).status_code == 401
        app.dependency_overrides[current_user] = lambda: b.users["editor"]
        response = client.post(
            path,
            data=dict(source_content_hash=file.content_hash, manifest=json.dumps(nodes)),
            files={"glb": ("preview.glb", raw, "model/gltf-binary")},
        )
        assert response.status_code == 201, response.text
        assert client.get(path).json()["source_content_hash"] == file.content_hash
        assert client.get(path + "/content").content == raw


def test_backup_restore_preserves_model_derivative(backend, tmp_path):
    from forgepdm.application import backups
    from forgepdm.application.authorization import AuthorizationService
    from forgepdm.infrastructure.database import Database
    from forgepdm.infrastructure.storage import FileStorage

    b = backend
    item, _, file = upload(b)
    raw, nodes = sample(item.current_revision_id)
    ModelPreviewService(b.database, b.storage, b.authorization).attach(
        b.users["editor"], file.id, file.content_hash, raw, nodes
    )
    backup = backups.create_backup(b.database, b.storage, tmp_path / "backups")
    restored = tmp_path / "restored"
    backups.restore_backup(
        backup["backup"], restored, live_database=b.database.path, live_storage=b.storage.root
    )
    db = Database(restored / "database.sqlite3")
    result = ModelPreviewService(db, FileStorage(restored / "files"), AuthorizationService(db)).get(
        b.users["viewer"], file.id
    )
    assert result[0].read_bytes() == raw


def test_dependency_access_is_checked_again_after_attachment(backend):
    from uuid import uuid4

    from test_manifests import edge

    from forgepdm.application.manifests import ManifestService

    b = backend
    parent, pds, pfile = upload(b)
    child, cds, cfile = upload(b)
    ManifestService(b.database, b.authorization, b.revisions).attach(
        b.users["editor"], pds.id, pfile.id, [edge(child, cds, cfile)]
    )
    raw, nodes = sample(child.current_revision_id)
    svc = ModelPreviewService(b.database, b.storage, b.authorization)
    svc.attach(b.users["editor"], pfile.id, pfile.content_hash, raw, nodes)
    with b.database.transaction() as c:
        project = str(uuid4())
        c.execute(
            "INSERT INTO projects(id,project_number,name,archived,created_at) VALUES (?, 'PRIVATE', 'Private', 0, '2026-11-30')",
            (project,),
        )
        c.execute("UPDATE project_items SET project_id=? WHERE item_id=?", (project, child.id))
    with pytest.raises(Forbidden):
        svc.get(b.users["viewer"], pfile.id)


def rewritten(raw, change):
    import json
    import struct

    size = struct.unpack_from("<I", raw, 12)[0]
    data = json.loads(raw[20 : 20 + size])
    binary = raw[28 + size :]
    change(data)
    text = json.dumps(data).encode()
    text += b" " * (-len(text) % 4)
    return (
        struct.pack("<4sII", b"glTF", 2, 28 + len(text) + len(binary))
        + struct.pack("<II", len(text), 0x4E4F534A)
        + text
        + struct.pack("<II", len(binary), 0x004E4942)
        + binary
    )


@pytest.mark.parametrize(
    "change",
    [
        lambda d: d["buffers"][0].update(uri="https://example.invalid/secret"),
        lambda d: d.update(extensions={"untrusted": {}}),
        lambda d: d["meshes"][0]["primitives"][0].update(indices=-1),
        lambda d: d["nodes"][0].update(translation=[float("nan"), 0, 0]),
        lambda d: d["accessors"][0].update(count=6000001),
    ],
)
def test_hostile_resource_or_geometry_is_rejected(change):
    with pytest.raises(ValueError):
        validate_glb(rewritten(sample()[0], change))
