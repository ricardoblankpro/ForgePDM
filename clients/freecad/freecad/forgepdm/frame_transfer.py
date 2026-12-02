"""Durable frozen frame bundles. HTTP/file I/O only; no CAD or Qt imports."""

import json
from pathlib import Path
from uuid import UUID
from zipfile import ZipFile, ZIP_STORED

from . import workspace as ws

JOURNAL = "frame-publication.json"


def pending(client, path, actor_id, revision_id):
    binding = ws.binding(path, client.base_url, require_uploaded=False)
    journal = binding["directory"] / JOURNAL
    if not journal.exists():
        return None
    if journal.is_symlink():
        raise ws.WorkspaceError("Frame journal must not be a symlink")
    value = json.loads(journal.read_text())
    for key, expected in dict(
        format=1, server_url=client.base_url, actor_id=actor_id, revision_id=revision_id
    ).items():
        if value.get(key) != expected:
            raise ws.WorkspaceError(
                "Frame journal belongs to a different actor, server or revision"
            )
    UUID(value["intent"]["operation_id"])
    if value.get("state") not in ("prepared", "committed", "acknowledged"):
        raise ws.WorkspaceError("Unsupported frame journal state")
    return (
        None
        if value["state"] == "acknowledged" and value.get("model_preview_state") != "pending"
        else value
    )


def freeze(client, path, actor_id, revision_id, intent, directory):
    binding = ws.binding(path, client.base_url, require_uploaded=False)
    directory = Path(directory)
    bundle = directory / "bundle.zip"
    with ZipFile(bundle, "x", compression=ZIP_STORED) as archive:
        archive.write(directory / "frame.FCStd", "frame.FCStd")
        for member in intent["members"]:
            name = "members/" + member["member_id"] + ".FCStd"
            archive.write(directory / name, name)
        if intent.get("drawing_pages") is not None:
            archive.write(directory / "drawings.zip", "drawings.zip")
    value = dict(
        format=1,
        server_url=client.base_url,
        actor_id=actor_id,
        revision_id=revision_id,
        state="prepared",
        intent=intent,
        bundle_path=str(bundle.relative_to(binding["root"])),
        bundle_hash=ws.digest(bundle, client._checkpoint)[0],
        model_previews=json.loads((directory / "model-previews.json").read_text())
        if (directory / "model-previews.json").is_file()
        else {},
    )
    with ws.locked(binding["root"], client.base_url):
        old = pending(client, path, actor_id, revision_id)
        if old:
            raise ws.WorkspaceError("A frame publication is already pending; resume it first")
        ws._atomic_json(binding["directory"] / JOURNAL, value)
    return value


def resume(client, path, actor_id, revision_id):
    value = pending(client, path, actor_id, revision_id)
    if value is None:
        return None
    binding = ws.binding(path, client.base_url, require_uploaded=False)
    result = client.frame_status(revision_id, value["intent"]["operation_id"])
    if result is None:
        if value["state"] == "committed":
            raise ws.WorkspaceError("Previously committed frame operation is missing on the server")
        bundle = ws._safe_path(binding["root"], value["bundle_path"])
        if ws.digest(bundle, client._checkpoint)[0] != value["bundle_hash"]:
            raise ws.WorkspaceError("Frozen frame bundle changed; original intent was preserved")
        try:
            result = client.publish_frame(revision_id, value["intent"], str(bundle))
        except Exception as error:
            # A definitive v2 rejection rolls back every acquisition. Preserve
            # the bundle as evidence, but allow a fresh review on the next try.
            # Ambiguous network failures and all legacy intents keep replaying.
            if value["intent"].get("format") in (2, 3) and getattr(error, "status", None) in (
                409,
                422,
            ):
                if client.frame_status(revision_id, value["intent"]["operation_id"]) is None:
                    with ws.locked(binding["root"], client.base_url):
                        current = pending(client, path, actor_id, revision_id)
                        if current and current["intent"] == value["intent"]:
                            journal = binding["directory"] / JOURNAL
                            journal.rename(
                                journal.with_name(
                                    "rejected-" + value["intent"]["operation_id"] + ".json"
                                )
                            )
            raise
    manifest = result.get("manifest", {})
    if (
        result.get("operation_id") != value["intent"]["operation_id"]
        or result.get("status") != "completed"
        or manifest.get("revision_id") != revision_id
        or manifest.get("source_content_hash") != value["intent"]["content_hash"]
        or {m["member_id"] for m in manifest.get("members", [])}
        != {m["member_id"] for m in value["intent"]["members"]}
    ):
        raise ws.WorkspaceError("Published frame differs from frozen intent")
    dataset = result.get("frame", {}).get("dataset", {})
    records = dataset.get("files", [])
    if (
        dataset.get("id") != manifest.get("source_dataset_id")
        or dataset.get("revision_id") != revision_id
        or len(records) != 1
        or records[0].get("id") != manifest.get("source_file_id")
        or (records[0].get("content_hash"), records[0].get("byte_size"))
        != (value["intent"]["content_hash"], value["intent"]["byte_size"])
    ):
        raise ws.WorkspaceError("Frame result source pins differ from frozen intent")
    by_member = {m["member_id"]: m for m in manifest["members"]}
    if len(by_member) != len(manifest["members"]):
        raise ws.WorkspaceError("Published frame contains duplicate member identities")
    for expected in value["intent"]["members"]:
        actual = by_member[expected["member_id"]]
        for field in ("occurrences", "fabrication", "grouping"):
            if field in expected and actual.get(field) != expected[field]:
                raise ws.WorkspaceError("Published member evidence differs from frozen intent")
        if (
            expected.get("target_revision_id")
            and not expected.get("next_revision")
            and actual.get("target_revision_id") != expected["target_revision_id"]
        ):
            raise ws.WorkspaceError("Published member revision differs from reviewed mapping")
        if expected.get("reuse"):
            if any(
                actual.get(k) != expected.get(k) for k in ("target_dataset_id", "target_file_id")
            ):
                raise ws.WorkspaceError("Reused member snapshot differs from reviewed pins")
        elif any(
            actual.get(k) != expected[k] for k in ("content_hash", "byte_size") if k in expected
        ):
            raise ws.WorkspaceError("Published member bytes differ from frozen intent")
    with ws.locked(binding["root"], client.base_url):
        current = pending(client, path, actor_id, revision_id)
        if current is None or current["intent"] != value["intent"]:
            raise ws.WorkspaceError("Frame journal changed during publication")
        value.update(state="committed", result=result)
        ws._atomic_json(binding["directory"] / JOURNAL, value)
        entry = binding["entry"]
        source_file = result["frame"]["dataset"]["files"][0]
        entry.update(
            dataset_id=manifest["source_dataset_id"],
            file_id=manifest["source_file_id"],
            content_hash=source_file["content_hash"],
            byte_size=source_file["byte_size"],
            working_hash=value["intent"]["content_hash"],
            frame_members=manifest,
            frame_operation_id=result["operation_id"],
        )
        ws._atomic_json(binding["directory"] / ws.MANIFEST, binding["ledger"])
    if not value.get("model_previews"):
        return result
    from . import model_preview

    bundle = ws._safe_path(binding["root"], value["bundle_path"])
    mappings = {
        o["object_name"]: m["target_revision_id"]
        for m in manifest["members"]
        for o in m["occurrences"]
    }
    for key, preview in value.get("model_previews", {}).items():
        preview = json.loads(json.dumps(preview))
        if key == "frame":
            record = source_file
            snapshot = bundle.with_name("frame.FCStd")
        else:
            member = by_member[key]
            record = dict(id=member["target_file_id"], content_hash=member["content_hash"])
            snapshot = bundle.parent / ("preview-" + key) / "model.FCStd"
        for node in preview["nodes"]:
            node["revision_id"] = (
                member["target_revision_id"]
                if key != "frame"
                else mappings.get(node["path"].split("/")[-1], node["revision_id"])
            )
        error = model_preview.send(client, record, snapshot, preview)
        if error:
            result["model_preview_warning"] = error
    with ws.locked(binding["root"], client.base_url):
        current = json.loads((binding["directory"] / JOURNAL).read_text())
        current["model_preview_state"] = (
            "pending" if result.get("model_preview_warning") else "completed"
        )
        ws._atomic_json(binding["directory"] / JOURNAL, current)
    return result


def acknowledge(client, path, actor_id, revision_id):
    binding = ws.binding(path, client.base_url, require_uploaded=False)
    with ws.locked(binding["root"], client.base_url):
        value = pending(client, path, actor_id, revision_id)
        if value is None or value["state"] != "committed":
            raise ws.WorkspaceError("Frame publication has not been confirmed")
        value["state"] = "acknowledged"
        ws._atomic_json(binding["directory"] / JOURNAL, value)
