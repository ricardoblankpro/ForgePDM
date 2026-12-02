"""Frozen frame intent recovery must never incorporate newer local edits."""

from pathlib import Path
from types import SimpleNamespace as NS
from uuid import uuid4

import pytest

from freecad.forgepdm import frame_transfer as ft, workspace as ws


def fixture(tmp_path):
    server = "http://fixture"
    path = Path(ws.prepare_working(server, tmp_path / "workspace"))
    path.write_bytes(b"frozen frame")
    bound = ws.binding(path, server, require_uploaded=False)
    rid, mid, actor = str(uuid4()), str(uuid4()), str(uuid4())
    bound["entry"].update(item_id=str(uuid4()), revision_id=rid)
    ws._atomic_json(bound["directory"] / ws.MANIFEST, bound["ledger"])
    directory = bound["root"] / ".forgepdm/uploads" / str(uuid4())
    (directory / "members").mkdir(parents=True)
    (directory / "frame.FCStd").write_bytes(path.read_bytes())
    (directory / "members" / (mid + ".FCStd")).write_bytes(b"geometry")
    intent = dict(
        operation_id=str(uuid4()),
        content_hash=ws.digest(path)[0],
        byte_size=path.stat().st_size,
        members=[dict(member_id=mid)],
        keep_checkout=True,
    )
    record = dict(
        id=str(uuid4()), content_hash=intent["content_hash"], byte_size=intent["byte_size"]
    )
    manifest = dict(
        format=1,
        revision_id=rid,
        source_content_hash=intent["content_hash"],
        source_dataset_id=str(uuid4()),
        source_file_id=record["id"],
        members=[dict(member_id=mid)],
    )
    result = dict(
        operation_id=intent["operation_id"],
        status="completed",
        manifest=manifest,
        frame=dict(dataset=dict(id=manifest["source_dataset_id"], revision_id=rid, files=[record])),
    )
    calls = []

    def publish(*args):
        calls.append(args)
        return result

    client = NS(
        base_url=server,
        _checkpoint=lambda: None,
        frame_status=lambda *args: None,
        publish_frame=publish,
    )
    return NS(
        path=path,
        actor=actor,
        rid=rid,
        client=client,
        intent=intent,
        directory=directory,
        result=result,
        calls=calls,
    )


def test_recovery_uses_frozen_bundle_and_preserves_newer_local_saved_bytes(tmp_path):
    f = fixture(tmp_path)
    ft.freeze(f.client, str(f.path), f.actor, f.rid, f.intent, str(f.directory))
    f.path.write_bytes(b"new local changes")
    assert ft.resume(f.client, str(f.path), f.actor, f.rid) == f.result
    assert f.path.read_bytes() == b"new local changes" and len(f.calls) == 1
    baseline = ws.binding(f.path, f.client.base_url)["entry"]
    assert baseline["working_hash"] == f.intent["content_hash"]
    f.client.frame_status = lambda *args: f.result
    ft.resume(f.client, str(f.path), f.actor, f.rid)
    assert len(f.calls) == 1
    ft.acknowledge(f.client, str(f.path), f.actor, f.rid)
    assert ft.pending(f.client, str(f.path), f.actor, f.rid) is None


def test_frozen_bundle_corruption_prevents_retry(tmp_path):
    f = fixture(tmp_path)
    ft.freeze(f.client, str(f.path), f.actor, f.rid, f.intent, str(f.directory))
    (f.directory / "bundle.zip").write_bytes(b"corrupted")
    with pytest.raises(ws.WorkspaceError, match="changed"):
        ft.resume(f.client, str(f.path), f.actor, f.rid)
    assert not f.calls


def test_frame_journal_cannot_cross_actor_or_revision(tmp_path):
    f = fixture(tmp_path)
    ft.freeze(f.client, str(f.path), f.actor, f.rid, f.intent, str(f.directory))
    with pytest.raises(ws.WorkspaceError, match="different actor"):
        ft.pending(f.client, str(f.path), str(uuid4()), f.rid)
    with pytest.raises(ws.WorkspaceError, match="different actor"):
        ft.pending(f.client, str(f.path), f.actor, str(uuid4()))


def test_preview_replay_maps_staged_part_to_published_revision(tmp_path, monkeypatch):
    import json
    from freecad.forgepdm import model_preview

    f = fixture(tmp_path)
    mid = f.intent["members"][0]["member_id"]
    target = str(uuid4())
    f.result["manifest"]["members"][0].update(
        target_revision_id=target,
        target_file_id=str(uuid4()),
        content_hash="a" * 64,
        occurrences=[dict(object_name="Beam")],
    )
    node = dict(path="Member", label="Member", revision_id=None)
    (f.directory / "model-previews.json").write_text(
        json.dumps({mid: dict(nodes=[node], content_hash="b" * 64)})
    )
    sent = []
    monkeypatch.setattr(
        model_preview,
        "send",
        lambda client, record, snapshot, metadata: sent.append((record, metadata)) or None,
    )
    ft.freeze(f.client, str(f.path), f.actor, f.rid, f.intent, str(f.directory))
    ft.resume(f.client, str(f.path), f.actor, f.rid)
    assert sent[0][1]["nodes"][0]["revision_id"] == target
    assert sent[0][0]["content_hash"] == "a" * 64
    ft.acknowledge(f.client, str(f.path), f.actor, f.rid)
    assert ft.pending(f.client, str(f.path), f.actor, f.rid) is None


def test_v2_definitive_rejection_archives_intent_for_fresh_review(tmp_path):
    from freecad.forgepdm.api import ForgePDMError

    f = fixture(tmp_path)
    f.intent["format"] = 2
    ft.freeze(f.client, str(f.path), f.actor, f.rid, f.intent, str(f.directory))

    def reject(*args):
        raise ForgePDMError("member snapshot changed", 409)

    f.client.publish_frame = reject
    with pytest.raises(ForgePDMError):
        ft.resume(f.client, str(f.path), f.actor, f.rid)
    assert ft.pending(f.client, str(f.path), f.actor, f.rid) is None
    assert (f.directory / "bundle.zip").exists()
    bound = ws.binding(f.path, f.client.base_url, require_uploaded=False)
    assert (bound["directory"] / ("rejected-" + f.intent["operation_id"] + ".json")).exists()


def test_v2_ambiguous_failure_keeps_frozen_replay(tmp_path):
    f = fixture(tmp_path)
    f.intent["format"] = 2
    ft.freeze(f.client, str(f.path), f.actor, f.rid, f.intent, str(f.directory))

    def lost(*args):
        raise TimeoutError("lost response")

    f.client.publish_frame = lost
    with pytest.raises(TimeoutError):
        ft.resume(f.client, str(f.path), f.actor, f.rid)
    assert ft.pending(f.client, str(f.path), f.actor, f.rid)
