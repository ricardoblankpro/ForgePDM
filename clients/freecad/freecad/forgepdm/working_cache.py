"""Account-owned, revision-addressed working files. Historical configurations stay isolated."""

import json
import os
import shutil
from pathlib import Path
from uuid import uuid4

from . import workspace as ws
from .jobs import Request


class MissingCheckoutFile(ws.WorkspaceError):
    pass


_session_locks = {}


def hold_session(root):
    # The OS releases this lock on normal exit and process crashes.
    key = (os.getpid(), root)
    if key in _session_locks:
        return
    path = ws._safe_path(root, ".forgepdm/session.lock")
    stream = path.open("a+b")
    try:
        if os.name == "nt":
            import msvcrt

            if stream.tell() == 0:
                stream.write(b"0")
                stream.flush()
            stream.seek(0)
            msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError as error:
        stream.close()
        raise ws.WorkspaceError("Close the other FreeCAD process using this workspace") from error
    _session_locks[key] = stream


def claim(root, server, actor):
    if not actor:
        raise ws.WorkspaceError("Sign in before opening a working cache")
    with ws.locked(root, server) as root:
        identity = ws._safe_path(root, ".forgepdm/identity.json")
        data = json.loads(identity.read_text())
        if "actor_id" not in data:
            if any((root / "working").glob("*/" + ws.MANIFEST)) or any(
                (root / "configurations").glob("*/" + ws.MANIFEST)
            ):
                raise ws.WorkspaceError(
                    "Select a fresh workspace in Configure Workspace for the working cache"
                )
        elif data["actor_id"] != actor:
            raise ws.WorkspaceError("Select this account's workspace in Configure Workspace")
        hold_session(root)
        if data.get("actor_id") != actor:
            ws._atomic_json(identity, dict(data, actor_id=actor))
    return root


def path_for(root, revision):
    return ws._safe_path(root, "working/" + ws._id(revision) + "/model.FCStd")


def reserve(root, server, actor, identity):
    root = claim(root, server, actor)
    path = path_for(root, identity["revision_id"])
    with ws.locked(root, server):
        path.parent.mkdir(parents=True, exist_ok=False)
        entry = dict(identity, path=path.name, workspace_record_version=3)
        ws._atomic_json(path.parent / ws.MANIFEST, ledger(path, server, entry))
    return str(path)


def ledger(path, server, entry):
    return dict(
        format=1, id=path.parent.name, server_url=server, state="working", documents=[entry]
    )


def is_cached(path, server):
    if not path or Path(path).parent.parent.name != "working":
        return False
    value = ws.working_path(path, server)
    return bool(
        value
        and value["entry"].get("workspace_record_version") == 3
        and path_for(value["root"], value["entry"]["revision_id"]) == Path(path)
    )


def pending_record(directory, *, cancelling=False):
    for name, complete in (
        ("part-checkin.json", "acknowledged"),
        ("frame-publication.json", "acknowledged"),
        ("graph-publication.json", "complete"),
        ("drawing-publication.json", "acknowledged"),
        ("checkout-cancel.json", "complete"),
        ("cancel-scope.json", "complete"),
    ):
        if cancelling and name in ("checkout-cancel.json", "cancel-scope.json"):
            continue
        path = ws._safe_path(directory, name)
        if path.exists():
            data = json.loads(path.read_text())
            if data.get("state") != complete:
                return path, data
    return None


def pending(directory, *, cancelling=False):
    record = pending_record(directory, cancelling=cancelling)
    if record:
        raise ws.WorkspaceError("Recover the pending operation before updating: " + str(record[0]))


def _identity(entry):
    return {
        "ItemId": entry["item_id"],
        "RevisionId": entry["revision_id"],
        "ItemNumber": entry["item_number"],
        "RevisionLabel": entry["revision_label"],
    }


def require_identity(metadata, entry):
    if any(getattr(metadata, field, None) != value for field, value in _identity(entry).items()):
        raise ws.WorkspaceError(
            "The document identity differs from its working file. Preserve edits separately, "
            "then close and reopen the revision from ForgePDM before editing."
        )


def _matches_saved_identity(tree, entry):
    properties = tree.find("./ObjectData/Object[@name='ForgePDM_Metadata']/Properties")
    if properties is None:
        return False
    for field, expected in _identity(entry).items():
        value = properties.find("./Property[@name='{}']/String".format(field))
        if value is None or value.get("value") != expected:
            return False
    return True


def save_restored(doc, gui_doc, path, entry, expected):
    # Only the managed file being reconstructed may be written. GUI Save can
    # prompt for format upgrades, save dependencies or return after Cancel.
    if Path(doc.FileName).resolve() != path or doc.save() is False:
        raise ws.WorkspaceError("Could not save the restored working file: " + str(path))
    tree, _ = ws.validate(path, expected, source_path=path)
    if not _matches_saved_identity(tree, entry):
        raise ws.WorkspaceError("Saved working file has incorrect ForgePDM metadata: " + str(path))
    gui_doc.Modified = False


def inspect_graph(client, root, revision, actor, restore=None, recovery=False, update_owned=False):
    """Resolve each recorded revision once. Only fetch CAD bytes for actual replacements."""
    root = claim(root, client.base_url, actor)
    result, visiting = {}, set()

    def visit(rid):
        if rid in visiting or len(visiting) >= 100 or len(result) >= 1000:
            raise ws.WorkspaceError("Working dependency cycle or unsupported graph size")
        if rid in result:
            return
        visiting.add(rid)
        path = path_for(root, rid)
        if (path.parent / "cache-restore.json").exists():
            raise ws.WorkspaceError(
                "An interrupted cache refresh needs recovery: " + str(path.parent)
            )
        status = client.revision_status([rid])["items"][0]
        if status["revision_id"] != rid or not status["available"]:
            raise ws.WorkspaceError("Revision is unavailable: " + rid)
        mine = (status.get("checkout") or {}).get("is_mine")
        existing = (
            ws.binding(path, client.base_url, False)["entry"]
            if (path.parent / ws.MANIFEST).exists()
            else None
        )
        if existing and (existing.get("item_id"), existing.get("revision_id")) != (
            status["item_id"],
            rid,
        ):
            raise ws.WorkspaceError("Revision identity differs from working cache: " + str(path))
        force = rid == revision and restore is not None
        pin = restore if force else status.get("latest_snapshot")
        if force and any(
            (status.get("latest_snapshot") or {}).get(k) != restore[k]
            for k in ("dataset_id", "file_id")
        ):
            raise ws.WorkspaceError("Restore snapshot changed; review the checkout again")
        if mine and not path.is_file() and not (recovery or force):
            raise MissingCheckoutFile(
                "Your checkout has no local file here. Use the original workspace or explicitly recover the uploaded snapshot."
            )
        same = (
            existing
            and pin
            and all(existing.get(k) == pin.get(k) for k in ("dataset_id", "file_id"))
        )
        change = force or not (
            existing and path.is_file() and ((mine and not update_owned) or same)
        )
        if not change:
            tree, refs = ws.inspect(path)
            # Older GUI saves could leave a clean ledger over a copied file
            # still identifying its source. Never replace a locally edited file.
            if tree.find(
                "./ObjectData/Object[@name='ForgePDM_Metadata']"
            ) is not None and not _matches_saved_identity(tree, existing):
                if not same:
                    raise ws.WorkspaceError(
                        "Working file identity mismatch. Preserve edits and review the server snapshot."
                    )
                change = True
        stamp = ws.digest(path)[0] if path.exists() and change else None
        if change:
            pending(path.parent, cancelling=force)
            if not force and stamp and (not existing or stamp != existing.get("working_hash")):
                raise ws.WorkspaceError("Saved local edits block refresh: " + str(path))
            if not pin:
                raise ws.WorkspaceError("This revision has no uploaded CAD snapshot to restore")
            with ws.locked(root, client.base_url):
                entry = ws.snapshot_entry(client, root, rid, pin["dataset_id"], pin["file_id"])
        else:
            entry = existing
        children = [ref["target_revision_id"] for ref in entry.get("references", [])]
        if not change and path.is_file():
            # Saved local assembly structure can differ from the uploaded manifest.
            children = []
            for ref in refs:
                target = (path.parent / ref["file"]).resolve()
                bound = ws.binding(target, client.base_url, False)
                if bound["root"] != root or not is_cached(target, client.base_url):
                    raise ws.WorkspaceError(
                        "Move the component into the current working cache before opening the assembly"
                    )
                children.append(bound["entry"]["revision_id"])
        for child in children:
            visit(child)
        result[rid] = dict(entry=entry, path=str(path), change=change, hash=stamp)
        visiting.remove(rid)

    visit(revision)
    return result


def replace(root, server, row):
    """Write a same-directory replacement after preserving the prior bytes and ledger."""
    entry = row["entry"]
    path = Path(row["path"])
    directory = path.parent
    with ws.locked(root, server):
        directory.mkdir(parents=True, exist_ok=True)
        if (ws.digest(path)[0] if path.exists() else None) != row["hash"]:
            raise ws.WorkspaceError("The working file changed during refresh: " + str(path))
        recovery = Path(root) / ".forgepdm/recovery" / uuid4().hex
        recovery.mkdir(parents=True)
        previous = directory / ws.MANIFEST
        for source in (path, previous):
            if source.exists():
                shutil.copy2(source, recovery / source.name)
        staged = directory / (uuid4().hex + ".FCStd")
        refs = entry.get("references", [])
        targets = {ref["target_file_id"]: path_for(root, ref["target_revision_id"]) for ref in refs}
        try:
            ws.rewrite(
                ws._safe_path(root, ".forgepdm/cache/" + entry["content_hash"]),
                staged,
                refs,
                targets,
            )
            ws._atomic_json(directory / "cache-restore.json", {"recovery": recovery.name})
            staged.replace(path)
            record = dict(
                entry, path=path.name, workspace_record_version=3, working_hash=ws.digest(path)[0]
            )
            ws._atomic_json(previous, ledger(path, server, record))
        finally:
            staged.unlink(missing_ok=True)


def rollback(path):
    journal = path.parent / "cache-restore.json"
    if not journal.exists():
        return
    root = path.parents[2]
    recovery = ws._safe_path(
        root, ".forgepdm/recovery/" + json.loads(journal.read_text())["recovery"]
    )
    for destination in (path, path.parent / ws.MANIFEST):
        saved = recovery / destination.name
        if saved.exists():
            shutil.copy2(saved, destination)
        else:
            destination.unlink(missing_ok=True)
    journal.unlink()


def finish(path, server):
    value = ws.binding(path, server, False)
    with ws.locked(value["root"], server):
        value["entry"]["working_hash"] = ws.digest(path)[0]
        ws._atomic_json(value["directory"] / ws.MANIFEST, value["ledger"])


def recompute_assembly(document):
    """Refresh native geometry and compatible generated members on the GUI thread."""
    from . import insertion, replacement

    repairs = []
    for obj in document.Objects:
        group = insertion.representation(obj)
        if group is None or any(group is entry[0] for entry in repairs):
            continue
        try:
            insertion.source(obj)
        except ws.WorkspaceError:
            original = insertion.identity_source(obj)
            repairs.append((group, original.Document))
    if not repairs:
        document.recompute()
        return
    before = replacement._joint_references(document)
    document.openTransaction("Refresh linked component representations")
    try:
        for group, source in repairs:
            insertion.retarget(group, source)
        document.recompute()
        if replacement._joint_references(document) != before:
            raise ws.WorkspaceError("Reconcile changed component joint references")
        replacement._check_errors(document)
        insertion.internal_names(document)
        document.commitTransaction()
    except BaseException:
        document.abortTransaction()
        document.recompute()
        raise


def open_revision(
    c,
    client,
    root,
    rid,
    *,
    restore=None,
    recovery=False,
    discard_paths=(),
    update_owned=False,
    activate=True,
):
    from . import cad, physical_materials, replacement, tree_labels

    actor = c.Session.user["id"]
    root = Path(root).resolve()
    # A process interruption before commit restores the prior working file on restart.
    claim(root, client.base_url, actor)
    loaded = {
        Path(d.FileName).resolve(): d for d in c.FreeCAD.listDocuments().values() if d.FileName
    }
    for journal in (root / "working").glob("*/cache-restore.json"):
        path = journal.parent / "model.FCStd"
        if path in loaded:
            raise ws.WorkspaceError(
                "Close the interrupted refresh document before retrying: " + str(path)
            )
        rollback(path)
    try:
        rows = yield Request(
            "Resolving working files…",
            inspect_graph,
            (client, root, rid, actor, restore, recovery, update_owned),
        )
    except MissingCheckoutFile:
        if (
            c.ask_choice(
                "Missing working file",
                "An owned checkout is missing from this workspace. Recover missing files from their latest uploaded snapshots?",
                ["Cancel", "Recover uploaded files"],
                "Cancel",
            )
            != "Recover uploaded files"
        ):
            raise ws.WorkspaceError("Working file recovery cancelled")
        rows = yield Request(
            "Recovering uploaded working files…",
            inspect_graph,
            (client, root, rid, actor, restore, True, update_owned),
        )
    c._guard_managed_session(client, actor)
    loaded = {
        Path(d.FileName).resolve(): d for d in c.FreeCAD.listDocuments().values() if d.FileName
    }
    changing = {Path(row["path"]) for row in rows.values() if row["change"]}
    if changing and c.FreeCADGui.Control.activeDialog():
        raise ws.WorkspaceError("Finish the active CAD operation before refreshing components")
    affected = []
    for path, doc in loaded.items():
        if changing and any(Path(d.FileName) in changing for d in cad.dependency_documents(doc)):
            if str(path) not in discard_paths and (
                cad.document_modified(doc) or doc.HasPendingTransaction
            ):
                raise ws.WorkspaceError("Open edits block refresh: " + doc.Label)
            if path not in changing and is_cached(path, client.base_url):
                record = ws.binding(path, client.base_url, False)["entry"]
                if str(path) not in discard_paths and ws.digest(path)[0] != record.get(
                    "working_hash"
                ):
                    raise ws.WorkspaceError("Saved parent edits block refresh: " + doc.Label)
            affected.append(
                (doc, cad.capture(doc, allow_modified=True), replacement._joint_references(doc))
            )
    changed, opened = [], []
    try:
        for revision, row in rows.items():
            path = Path(row["path"])
            doc = loaded.get(path)
            if row["change"]:
                changed.append(path)
                replace(root, client.base_url, row)
                physical_materials.preload(path)
                if doc is not None:
                    doc.restore()
            if doc is None:
                doc = c.FreeCAD.openDocument(str(path), revision != rid or not activate)
                opened.append(doc)
            if row["change"]:
                cad.restore_weld_symbols(doc)
                old_item = getattr(doc.getObject("ForgePDM_Metadata"), "ItemId", "")
                cad.restore_metadata(doc, row["entry"], client.base_url, c._set_metadata)
                doc.Label = row["entry"]["item_number"] + "-" + row["entry"]["revision_label"]
                cad.recompute_for_save(doc)
                if old_item and old_item != row["entry"]["item_id"]:
                    # Copied occurrence keys and labels still refer to the source graph.
                    if tree_labels.refresh(doc)["changed"]:
                        cad.recompute_for_save(doc)
                cad.settle_techdraw(doc)
                expected = [
                    dict(ref, target_path=str(path_for(root, ref["target_revision_id"])))
                    for ref in row["entry"]["references"]
                ]
                save_restored(doc, c.FreeCADGui.getDocument(doc.Name), path, row["entry"], expected)
                actual = cad.capture(doc, allow_modified=True)
                if {
                    (r["object_name"], r["target_path"], r["target_object_name"]) for r in actual
                } != {
                    (r["object_name"], r["target_path"], r["target_object_name"]) for r in expected
                }:
                    raise ws.WorkspaceError(
                        "The refreshed CAD references require repair: " + doc.Label
                    )
                finish(path, client.base_url)
            require_identity(doc.getObject("ForgePDM_Metadata"), row["entry"])
            loaded[path] = doc
        for parent, previous, joints in affected:
            if Path(parent.FileName) not in changing:
                parent.recompute()
                replacement._check_errors(parent)
                if (
                    replacement._joint_references(parent) != joints
                    or cad.capture(parent, allow_modified=True) != previous
                ):
                    raise ws.WorkspaceError(
                        "Refresh would break a parent reference: " + parent.Label
                    )
        for path in changed:
            (path.parent / "cache-restore.json").unlink()
    except BaseException:
        for doc in reversed(opened):
            c.FreeCAD.closeDocument(doc.Name)
        for path in reversed(changed):
            rollback(path)
        for doc, _, _ in affected:
            if Path(doc.FileName) in changed:
                doc.restore()
            doc.recompute()
        raise
    doc = loaded[path_for(root, rid)]
    if not activate:
        return doc
    c.FreeCAD.setActiveDocument(doc.Name)
    gui_doc = c.FreeCADGui.getDocument(doc.Name)
    if gui_doc.activeView() is None:
        gui_doc.createView("Gui::View3DInventor")
    return doc
