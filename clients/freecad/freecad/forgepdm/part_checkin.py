"""Durable, credential-free recovery for one atomic native check-in operation."""

import json
from pathlib import Path
from uuid import UUID, uuid4

from . import automatic_drawings, fcstd, thumbnail_transfer, workspace as ws

JOURNAL = "part-checkin.json"


def _load(value, client, revision_id, item_id, actor_id):
    path = value["directory"] / JOURNAL
    if not path.exists():
        return None
    if path.is_symlink():
        raise ws.WorkspaceError("Check-in journal must not be a symlink")
    operation = json.loads(path.read_text())
    if any(
        operation.get(key) != expected
        for key, expected in {
            "server_url": client.base_url,
            "revision_id": revision_id,
            "item_id": item_id,
            "actor_id": actor_id,
            "source_path": value["entry"]["path"],
        }.items()
    ):
        raise ws.WorkspaceError(
            "Pending check-in belongs to a different user, server or revision; it was preserved"
        )
    if operation.get("format") not in (1, 2) or (
        operation.get("format") == 2
        and (not operation.get("drawing_pages") or not operation.get("drawing_bundle_hash"))
    ):
        raise ws.WorkspaceError("Unsupported or incomplete native publication journal")
    if operation.get("drawing_pages") and operation["format"] != 2:
        raise ws.WorkspaceError("Combined CAD/PDF publication requires a format-2 journal")
    if operation.get("state") not in ("prepared", "committed", "acknowledged"):
        raise ws.WorkspaceError("Unknown check-in journal state; it was preserved")
    operation.setdefault("references", [])
    UUID(operation["operation_id"])
    relative = Path(operation["snapshot_path"])
    if (
        len(relative.parts) != 4
        or relative.parts[:2] != (".forgepdm", "uploads")
        or relative.name != "model.FCStd"
    ):
        raise ws.WorkspaceError("Invalid check-in snapshot path")
    UUID(relative.parts[2])
    ws._safe_path(value["root"], operation["snapshot_path"])
    return operation


def _guard_current(value, operation):
    journal = value["directory"] / JOURNAL
    if journal.is_symlink():
        raise ws.WorkspaceError("Check-in journal must not be a symlink")
    current = json.loads(journal.read_text())
    if current.get("references", []) != operation.get("references", []):
        raise ws.WorkspaceError("Pending CAD references changed; journal was preserved")
    if any(current.get(k) != operation.get(k) for k in ("drawing_pages", "drawing_bundle_hash")):
        raise ws.WorkspaceError("Pending drawing intent changed; journal was preserved")
    if current.get("thumbnail") != operation.get("thumbnail"):
        raise ws.WorkspaceError("Pending preview intent changed; journal was preserved")
    for field in (
        "format",
        "operation_id",
        "keep_checkout",
        "expected_baseline",
        "content_hash",
        "expected_checkout_id",
        "expected_checkout_version",
    ):
        if current.get(field) != operation.get(field):
            raise ws.WorkspaceError(
                "A newer local check-in operation exists; the previous result remains on the server"
            )


def _resolve(client, value, operation):
    result = client.part_checkin_status(operation["revision_id"], operation["operation_id"])
    if result is None:
        if operation["state"] in ("committed", "acknowledged"):
            raise ws.WorkspaceError(
                "Previously committed check-in is no longer on this server; journal was preserved"
            )
        snapshot = ws._safe_path(value["root"], operation["snapshot_path"])
        if ws.digest(snapshot, client._checkpoint) != (
            operation["content_hash"],
            operation["byte_size"],
        ):
            raise ws.WorkspaceError(
                "The pending check-in snapshot changed; no replacement bytes were uploaded"
            )
        if operation.get("drawing_pages"):
            bundle = snapshot.with_name(automatic_drawings.BUNDLE)
            if ws.digest(bundle, client._checkpoint)[0] != operation.get("drawing_bundle_hash"):
                raise ws.WorkspaceError(
                    "Frozen CAD/PDF bundle changed; pending operation was preserved"
                )
        fcstd.validate(snapshot, operation.get("references", []))
        result = client.upload_part_checkin(str(snapshot), operation)
    dataset = result.get("dataset", {})
    files = dataset.get("files", [])
    if (
        result.get("operation_id") != operation["operation_id"]
        or result.get("revision_id") != operation["revision_id"]
        or result.get("status") != "completed"
        or len(files) != 1
        or dataset.get("revision_id") != operation["revision_id"]
        or dataset.get("created_by") != operation["actor_id"]
        or (files[0].get("content_hash"), files[0].get("byte_size"))
        != (operation["content_hash"], operation["byte_size"])
    ):
        raise ws.WorkspaceError(
            "Check-in result differs from the recorded operation; journal was preserved"
        )
    record = files[0]
    if operation.get("drawing_pages"):
        drawing = result.get("drawings") or {}
        actual = drawing.get("pages", [])
        if (
            drawing.get("source_dataset_id") != dataset["id"]
            or drawing.get("source_file_id") != record["id"]
            or drawing.get("source_content_hash") != record["content_hash"]
            or drawing.get("operation_id") != operation["operation_id"]
            or drawing.get("revision_id") != operation["revision_id"]
            or len(actual) != len(operation["drawing_pages"])
            or any(
                any(p.get(k) != v for k, v in expected.items())
                for expected, p in zip(operation["drawing_pages"], actual)
            )
        ):
            raise ws.WorkspaceError(
                "Published PDFs differ from the frozen native/PDF intent; journal was preserved"
            )
    with ws.locked(value["root"], client.base_url):
        _guard_current(value, operation)
        operation.update(state="committed", result=result)
        ws._atomic_json(value["directory"] / JOURNAL, operation)
    manifest = client.get_manifest(dataset["id"])
    if (
        manifest is None
        or manifest["source_file_id"] != record["id"]
        or manifest["profile"] not in ("freecad-app-link-v1", "freecad-fasteners-v1")
        or manifest["references"] != operation.get("references", [])
    ):
        raise ws.WorkspaceError("The committed CAD manifest is inconsistent; journal was preserved")
    try:
        changed = (
            ws.digest(value["directory"] / operation["source_path"], client._checkpoint)[0]
            != operation["content_hash"]
        )
    except (OSError, ws.WorkspaceError):
        changed = True
    with ws.locked(value["root"], client.base_url):
        _guard_current(value, operation)
        ledger = json.loads((value["directory"] / ws.MANIFEST).read_text())
        entry = next(row for row in ledger["documents"] if row["path"] == operation["source_path"])
        entry.update(
            item_id=operation["item_id"],
            revision_id=operation["revision_id"],
            dataset_id=dataset["id"],
            file_id=record["id"],
            content_hash=record["content_hash"],
            byte_size=record["byte_size"],
            working_hash=record["content_hash"],
            references=operation.get("references", []),
        )
        ws._atomic_json(value["directory"] / ws.MANIFEST, ledger)
        operation["state"] = "acknowledged"
        ws._atomic_json(value["directory"] / JOURNAL, operation)
    snapshot = ws._safe_path(value["root"], operation["snapshot_path"])
    preview_warning = (
        "CAD saved successfully; its preview could not be associated with this snapshot."
        if operation.get("thumbnail_requested") and not operation.get("thumbnail")
        else None
    )
    if operation.get("thumbnail") and operation.get("thumbnail_state") != "completed":
        preview_warning = thumbnail_transfer.send(client, record, snapshot, operation["thumbnail"])
        if not preview_warning:
            with ws.locked(value["root"], client.base_url):
                _guard_current(value, operation)
                operation["thumbnail_state"] = "completed"
                ws._atomic_json(value["directory"] / JOURNAL, operation)
            try:
                thumbnail_transfer.remove(snapshot)
            except OSError:
                pass
    # Only proven internal sidecars/snapshots may be removed after durable records.
    try:
        bundle = snapshot.with_name(automatic_drawings.BUNDLE)
        if (
            operation.get("drawing_bundle_hash")
            and bundle.exists()
            and ws.digest(bundle)[0] == operation["drawing_bundle_hash"]
        ):
            bundle.chmod(0o600)
            bundle.unlink()
        snapshot.chmod(0o600)
        snapshot.unlink()
        snapshot.parent.rmdir()
    except OSError:
        pass  # A retained local orphan is safer than losing recovery metadata.
    return dict(result, local_changes_remain=changed, thumbnail_warning=preview_warning)


def resume(client, path, revision_id, item_id, actor_id, keep_checkout=None):
    if not path or ws.working_path(path, client.base_url) is None:
        return None
    value = ws.binding(path, client.base_url, require_uploaded=False)
    with ws.locked(value["root"], client.base_url):
        operation = _load(value, client, revision_id, item_id, actor_id)
    if (
        operation
        and keep_checkout is not None
        and bool(operation.get("keep_checkout")) != keep_checkout
    ):
        if operation["state"] == "acknowledged":
            return None
        raise ws.WorkspaceError(
            "Resolve the pending Upload or Check In using its original command first"
        )
    if operation and operation["state"] == "acknowledged":
        checkout = client.get_checkout(revision_id)
        if checkout is not None:
            return None
    return _resolve(client, value, operation) if operation else None


def checkin(
    client,
    path,
    revision_id,
    item_id,
    actor_id,
    references=(),
    preview=None,
    keep_checkout=False,
    drawings=None,
    expected_checkout=None,
    bom_candidate=None,
):
    result = resume(client, path, revision_id, item_id, actor_id, keep_checkout=keep_checkout)
    if result is not None:
        return result
    checkout = client.get_checkout(revision_id)
    if not checkout or checkout["user_id"] != actor_id:
        raise ws.WorkspaceError("Acquire your own checkout before checking in this revision")
    if expected_checkout and any(checkout[k] != expected_checkout[k] for k in ("id", "version")):
        raise ws.WorkspaceError("Checkout changed during publication")
    value = ws.binding(path, client.base_url, require_uploaded=False)
    with ws.locked(value["root"], client.base_url):
        operation = _load(value, client, revision_id, item_id, actor_id)
        if (
            operation is not None
            and operation["state"] == "acknowledged"
            and (operation["expected_checkout_id"], operation["expected_checkout_version"])
            != (checkout["id"], checkout["version"])
        ):
            operation = None
        if (
            operation is not None
            and operation["state"] == "acknowledged"
            and (
                bool(operation.get("keep_checkout")) != keep_checkout
                or ws.digest(path)[0] != operation["content_hash"]
                or operation.get("drawing_pages") != (drawings or {}).get("pages")
                or (
                    (operation.get("automatic_bom") or {}).get("policy_version")
                    != (bom_candidate or {}).get("policy_version")
                )
            )
        ):
            operation = None
        if operation is None:
            bound = ws.bind_references(client, references)
            saved = ws.snapshot(client, path, bound)
            drawing_fields = (
                automatic_drawings.freeze_bundle(saved, drawings, bound, client._checkpoint)
                if drawings is not None
                else {}
            )
            thumbnail = thumbnail_transfer.prepare(saved, preview)
            serialized = sorted(
                [
                    {key: value for key, value in ref.items() if key != "target_path"}
                    for ref in bound
                ],
                key=lambda ref: (ref["object_name"], ref["property_name"]),
            )
            Path(saved["directory"]).chmod(0o700)
            Path(saved["path"]).chmod(0o400)
            operation = dict(
                **drawing_fields,
                references=serialized,
                format=2 if drawing_fields else 1,
                state="prepared",
                server_url=client.base_url,
                actor_id=actor_id,
                item_id=item_id,
                revision_id=revision_id,
                operation_id=str(uuid4()),
                source_path=value["entry"]["path"],
                expected_checkout_id=checkout["id"],
                expected_checkout_version=checkout["version"],
                content_hash=saved["content_hash"],
                byte_size=saved["byte_size"],
                snapshot_path=Path(saved["path"]).relative_to(value["root"]).as_posix(),
            )
            from .editing import baseline

            operation["expected_baseline"] = baseline(value["entry"])
            if bom_candidate is not None:
                from .automatic_bom import for_snapshot

                operation["automatic_bom"] = for_snapshot(bom_candidate, saved["content_hash"])
            if keep_checkout:
                operation["keep_checkout"] = True
            if thumbnail:
                operation["thumbnail"] = thumbnail
            if preview is not None:
                operation["thumbnail_requested"] = True
            ws._atomic_json(value["directory"] / JOURNAL, operation)
    return _resolve(client, value, operation)


def abandon(client, path, revision_id, item_id, actor_id):
    value = ws.binding(path, client.base_url, require_uploaded=False)
    with ws.locked(value["root"], client.base_url):
        operation = _load(value, client, revision_id, item_id, actor_id)
    if operation is None:
        return
    if (
        operation["state"] != "prepared"
        or client.part_checkin_status(revision_id, operation["operation_id"]) is not None
    ):
        raise ws.WorkspaceError(
            "This operation committed; recover its result before starting another"
        )
    checkout = client.get_checkout(revision_id)
    if checkout is not None and (checkout["id"], checkout["version"]) == (
        operation["expected_checkout_id"],
        operation["expected_checkout_version"],
    ):
        raise ws.WorkspaceError(
            "The original lease is still valid; resolve its operation before starting another"
        )
    if client.part_checkin_status(revision_id, operation["operation_id"]) is not None:
        raise ws.WorkspaceError("The original operation committed; recover it first")
    with ws.locked(value["root"], client.base_url):
        current = _load(value, client, revision_id, item_id, actor_id)
        if current != operation:
            raise ws.WorkspaceError("Pending operation changed; review it again")
        archive = value["directory"] / ("part-checkin-" + operation["operation_id"] + ".json")
        if archive.exists():
            raise ws.WorkspaceError(
                "A recovery archive already exists; pending operation was preserved"
            )
        ws._atomic_json(archive, dict(operation, state="abandoned"))
        (value["directory"] / JOURNAL).unlink()
