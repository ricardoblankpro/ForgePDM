"""Geometry sharing, unit conversion, and frozen 3D sidecar recovery."""

import json
import struct
from types import SimpleNamespace
from freecad.forgepdm import model_preview as model


def triangle(path="Part", offset=0):
    return (
        dict(path=path, label=path, revision_id=None),
        [(offset, 0, 0), (offset + 100, 0, 0), (offset, 0, 50)],
        [(0, 1, 2)],
        (0.5, 0.5, 0.5),
    )


def test_translated_occurrences_share_mesh_and_keep_distinct_placements():
    raw, nodes = model.encode([triangle(), triangle("Repeated", 200)])
    count = struct.unpack_from("<I", raw, 12)[0]
    gltf = json.loads(raw[20 : 20 + count])
    assert len(gltf["meshes"]) == 1 and len(gltf["nodes"]) == 2
    assert gltf["nodes"][1]["translation"] == [0.2, 0.0, 0.0]
    assert gltf["accessors"][0]["max"] == [0.1, 0.05, 0.0]
    assert nodes[0]["path"] != nodes[1]["path"]


def test_model_sidecar_refuses_changed_bytes_without_upload(tmp_path):
    raw, nodes = model.encode([triangle()])
    frozen = model.prepare(
        dict(directory=str(tmp_path), content_hash="a" * 64),
        dict(source_content_hash="a" * 64, model_preview=(raw, nodes)),
    )
    path = tmp_path / "model-preview.glb"
    path.chmod(0o600)
    path.write_bytes(b"changed")
    client = SimpleNamespace(_json_request=lambda *a: dict(profile="triangles-v1"))
    warning = model.send(
        client, dict(id="file", content_hash="a" * 64), tmp_path / "model.FCStd", frozen
    )
    assert "3D preview unavailable" in warning


def test_wrong_source_never_prepares_geometry_sidecar(tmp_path):
    assert (
        model.prepare(
            dict(directory=str(tmp_path), content_hash="a" * 64),
            dict(source_content_hash="b" * 64, model_preview=model.encode([triangle()])),
        )
        is None
    )
    assert not list(tmp_path.iterdir())


def test_optional_preview_failure_cannot_block_an_unsaved_document(monkeypatch):
    from freecad.forgepdm import thumbnail_render

    def fail(*args):
        raise ValueError("No saved source")

    monkeypatch.setattr(thumbnail_render, "capture", fail)
    monkeypatch.setattr(model, "capture", fail)
    assert thumbnail_render.optional(SimpleNamespace(FileName="")) is None
