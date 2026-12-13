"""One managed editing transition, preserving snapshots and local recovery copies."""

import json
from pathlib import Path
from uuid import uuid4

from . import cad, working_cache, workspace as ws
from .jobs import Request


def baseline(entry):
    source = entry.get("published_source", entry) if entry.get("local_generation_id") else entry
    return {key: source.get(key) for key in ("dataset_id", "file_id")}


def current(client, document):
    value = ws.binding(document.FileName, client.base_url, False)
    rid = document.getObject("ForgePDM_Metadata").RevisionId
    response = yield Request("Checking latest uploaded snapshot…", client.revision_status, ([rid],))
    if any(r.get("available") is False for r in response["items"]):
        raise ws.WorkspaceError(
            "The selected revision is unavailable; server state could not be verified"
        )
    latest = next(
        (r.get("latest_snapshot") for r in response["items"] if r["revision_id"] == rid), None
    )
    return value, latest, baseline(value["entry"]) == baseline(latest or {})


def prepare(c, client, document):
    control = getattr(c.FreeCADGui, "Control", None)
    if control is not None and control.activeDialog():
        raise ws.WorkspaceError("Finish the active CAD operation before checking out")
    document = c._open_editing_document(client, document)
    if document is None:
        return None
    meta = c._require_metadata(document)
    yield from c._editable(client, meta)
    original = ws.binding(document.FileName, client.base_url, False)
    for journal_name in ("part-checkin.json", "frame-publication.json"):
        journal = original["directory"] / journal_name
        if journal.exists():
            if journal.is_symlink():
                raise ws.WorkspaceError("Publication journal must not be a symlink")
            if json.loads(journal.read_text()).get("state") != "acknowledged":
                raise ws.WorkspaceError(
                    "Recover the pending publication using its original Upload or Check In action before Check Out"
                )
    name, rid = document.Name, meta.RevisionId
    if working_cache.is_cached(document.FileName, client.base_url):
        actor = c.Session.user["id"]
        root = working_cache.claim(original["root"], client.base_url, actor)
        working_cache.pending(original["directory"])
        previous = yield Request("Checking checkout owner…", client.get_checkout, (rid,))
        if previous and previous["user_id"] != actor:
            raise ws.WorkspaceError("Another user owns this checkout")
        if not previous or not Path(document.FileName).is_file():
            document = yield from working_cache.open_revision(c, client, root, rid)
        lease = yield Request(
            "Acquiring or renewing checkout…",
            client.acquire_checkout,
            (rid,),
            mutates=True,
            cancellable=False,
        )
        document = c._guard_document(name, rid)
        if not previous:
            _, _, matches = yield from current(client, document)
            if not matches:
                raise ws.WorkspaceError(
                    "A newer upload arrived during checkout. Review the server update before publishing"
                )
        c.tree_observer.allow_edit(document, lease, client, c.Session.user)
        return document
    lease = yield Request(
        "Acquiring or renewing checkout…",
        client.acquire_checkout,
        (rid,),
        mutates=True,
        cancellable=False,
    )
    document = c._guard_document(name, rid)
    value, latest, matches = yield from current(client, document)
    document = c._guard_document(name, rid)
    working = ws.working_path(document.FileName, client.base_url)
    if working and working["entry"].get("publication_staging"):
        raise ws.WorkspaceError(
            "Activate the original working document; this is a publication recovery copy"
        )
    dirty = cad.document_modified(document) or ws.digest(document.FileName)[0] != value[
        "entry"
    ].get("working_hash")
    carry = False
    if not matches:
        answer = c.ask_choice(
            "Newer server snapshot",
            "This revision has a newer uploaded snapshot. Local changes cannot overwrite it.",
            ["Use Latest Server Snapshot", "Cancel"],
            "Cancel",
        )
        if answer != "Use Latest Server Snapshot":
            return None
    elif not working and dirty:
        answer = c.ask_choice(
            "Snapshot has local changes",
            "Choose the source for the editable working copy.",
            ["Carry Changes into Working Copy", "Start from Uploaded Snapshot", "Cancel"],
            "Carry Changes into Working Copy",
        )
        if answer not in ("Carry Changes into Working Copy", "Start from Uploaded Snapshot"):
            return None
        carry = answer == "Carry Changes into Working Copy"
    if matches and working:
        c.FreeCAD.Console.PrintMessage("ForgePDM: checkout renewed; working copy retained.\n")
        c.tree_observer.allow_edit(document, lease, client, c.Session.user)
        return document
    recovery = None
    if dirty:
        recovery = value["root"] / ".forgepdm" / "recovery" / uuid4().hex
        recovery.mkdir(parents=True)
        refs = cad.capture(document)
        document.saveCopy(str(recovery / "model.FCStd"))
        yield Request(
            "Verifying recovery component paths…",
            ws.rebase_recovery,
            (document.FileName, str(recovery / "model.FCStd"), refs),
        )
        c.FreeCAD.Console.PrintMessage(
            "ForgePDM: local changes preserved in " + str(recovery) + "\n"
        )
    if carry:
        refs = cad.capture(document)
        path = yield Request(
            "Preparing working copy with local changes…",
            ws.fork_current,
            (client.base_url, document.FileName, str(recovery / "model.FCStd"), refs),
        )
        document = c.FreeCAD.openDocument(path)
    else:
        if latest is None:
            raise ws.WorkspaceError("No uploaded native snapshot is available for this revision")
        config = yield Request(
            "Retrieving exact server snapshot…",
            client.retrieve_configuration,
            (str(value["root"]), rid, latest["dataset_id"], latest["file_id"]),
        )
        opened = cad.open_configuration(config, c._set_metadata)
        yield Request("Recording verified snapshot…", client.finish_configuration, (config,))
        snapshot = opened["root"]
        refs = cad.capture(snapshot)
        path = yield Request(
            "Preparing separate working copy…", client.fork_working, (snapshot.FileName, refs)
        )
        document = c.FreeCAD.openDocument(path)
    c.FreeCAD.setActiveDocument(document.Name)
    document.Label = meta.ItemNumber + "-" + meta.RevisionLabel
    c.tree_observer.allow_edit(document, lease, client, c.Session.user)
    c.FreeCAD.Console.PrintMessage("ForgePDM: checkout ready; managed working copy active.\n")
    return document


def ensure(c, client, document):
    if ws.working_path(document.FileName, client.base_url) is not None:
        if not working_cache.is_cached(document.FileName, client.base_url):
            return document
        value = ws.binding(document.FileName, client.base_url, False)
        working_cache.claim(value["root"], client.base_url, c.Session.user["id"])
        lease = yield Request(
            "Checking checkout…", client.get_checkout, (value["entry"]["revision_id"],)
        )
        if lease and lease["user_id"] == c.Session.user["id"]:
            c.tree_observer.allow_edit(document, lease, client, c.Session.user)
            return document
    if (
        c.ask_choice(
            "Managed working copy required",
            "This action needs an editable working copy.",
            ["Check Out and Continue", "Cancel"],
            "Check Out and Continue",
        )
        != "Check Out and Continue"
    ):
        return None
    return (yield from prepare(c, client, document))
