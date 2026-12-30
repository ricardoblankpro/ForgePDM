"""Reviewed child-first operations over live revision-addressed working files."""

import json
from pathlib import Path
from uuid import UUID, uuid4

from . import cad, checkout_cancel, frame_transfer, frame_workflow, managed_session as graph
from . import working_cache as cache, workspace as ws
from .jobs import Request


def held_members(client, entry, actor):
    operation = entry.get("frame_operation_id")
    if not operation:
        return []
    receipt = client.frame_status(entry["revision_id"], operation)
    result = []
    for held in (receipt or {}).get("held_checkouts", []):
        current = client.get_checkout(held["revision_id"])
        if (
            current
            and current["user_id"] == actor
            and all(current[k] == held[k] for k in ("id", "version"))
        ):
            result.append(held)
    return result


def review(client, nodes, root, dirty, actor, checkin):
    needs = graph.publication_requirements(client, nodes, root, dirty=dirty, include_root=False)
    rows = {}
    for path in graph.publication_order(nodes, root):
        ident = nodes[path]["identity"]
        rid = ident["revision_id"]
        value = ws.binding(path, client.base_url, False)
        if (
            not cache.is_cached(path, client.base_url)
            or value["root"] != ws.binding(root, client.base_url, False)["root"]
        ):
            raise ws.WorkspaceError("Open the whole assembly from one working cache")
        cache.pending(value["directory"])
        status = client.revision_status([rid])["items"][0]
        if not status.get("available"):
            raise ws.WorkspaceError("Revision is unavailable: " + ident["item_number"])
        lease = client.get_checkout(rid)
        mine = lease and lease["user_id"] == actor
        if needs[path]:
            if (
                status["lifecycle_state"] != "working"
                or not status["can_edit"]
                or lease
                and not mine
            ):
                raise ws.WorkspaceError(
                    "Cannot publish "
                    + ident["item_number"]
                    + ": check lifecycle, access and checkout owner"
                )
            if any(
                (status.get("latest_snapshot") or {}).get(k) != value["entry"].get(k)
                for k in ("dataset_id", "file_id")
            ):
                raise ws.WorkspaceError(
                    "Update stale revision " + ident["item_number"] + " before publication"
                )
        rows[path] = dict(
            publish=needs[path],
            lease=lease,
            release=lease if checkin and mine and not needs[path] else None,
        )
        if checkin and not needs[path]:
            members = held_members(client, value["entry"], actor)
            covered = {node["identity"]["revision_id"] for node in nodes.values()}
            rows[path]["member_releases"] = [m for m in members if m["revision_id"] not in covered]
    return rows


def describe(rows, nodes, checkin):
    lines = []
    for path, row in rows.items():
        if row.get("member_releases"):
            lines.append(
                "Release {} enrolled frame member checkout(s) for {}".format(
                    len(row["member_releases"]), nodes[path]["identity"]["item_number"]
                )
            )
        if row["publish"]:
            action = "Check in" if checkin else "Upload"
            if not row["lease"]:
                action = "Acquire checkout and " + action.lower()
        elif row["release"]:
            action = "Release unchanged checkout"
        else:
            continue
        lines.append(action + "  " + nodes[path]["identity"]["item_number"])
    return "\n".join(lines)


def save_state(plan):
    ws._atomic_json(Path(plan["journal"]), plan)


def release_unchanged(client, rid, lease):
    current = client.get_checkout(rid)
    if current and current["id"] == lease["id"]:
        if current["version"] != lease["version"]:
            raise ws.WorkspaceError(
                "Checkout was renewed after review; its newer lease was preserved"
            )
        client.checkin(rid, checkout=lease)


def live_graph(document):
    docs = cad.dependency_documents(document)
    return cad.capture_graph(document, allow_modified=True), [
        d.FileName for d in docs if cad.document_modified(d)
    ]


def _changed_saved_documents(server, paths):
    return {
        path
        for path in paths
        if ws.digest(path)[0] != ws.binding(path, server, False)["entry"].get("working_hash")
    }


def recompute_for_publication(client, document):
    documents = cad.dependency_documents(document)
    paths = tuple(doc.FileName for doc in documents)
    if not all(paths):
        raise ws.WorkspaceError("Save all assembly dependencies in the working cache first.")
    changed = yield Request(
        "Checking saved dependency changes…", _changed_saved_documents, (client.base_url, paths)
    )
    if (
        cad.dependency_documents(document) != documents
        or tuple(doc.FileName for doc in documents) != paths
    ):
        raise ws.WorkspaceError(
            "The open assembly changed during recompute preparation. Try again."
        )
    changed.update(doc.FileName for doc in documents if cad.document_modified(doc))
    cad.recompute_assembly_graph(document, changed_paths=changed)


def offer_all(c, client, doc, checkin):
    if (
        not cache.is_cached(doc.FileName, client.base_url)
        or len(cad.dependency_documents(doc)) == 1
    ):
        return False
    directory = ws.binding(doc.FileName, client.base_url, False)["directory"]
    journal = ws._safe_path(directory, "graph-publication.json")
    if journal.exists() and json.loads(journal.read_text())["state"] != "complete":
        yield from publish(c, client, doc, checkin)
        return True
    nodes, dirty = live_graph(doc)
    needs = yield Request(
        "Checking component changes…",
        graph.publication_requirements,
        (client, nodes, doc.FileName),
        dict(dirty=dirty, include_root=False),
    )
    if not any(needed for path, needed in needs.items() if path != doc.FileName):
        return False
    command = "Check In All" if checkin else "Upload All"
    if (
        c.ask_choice(
            "Changed components",
            "Component changes need publication with this assembly.",
            [command, "Cancel"],
            command,
        )
        == command
    ):
        yield from publish(c, client, doc, checkin)
    return True


def can_review_unsent_root(plan):
    """Only an unsent native assembly upload may be superseded after child completion."""
    root = plan["root"]
    step = plan["steps"][root]
    if (
        plan["checkin"]
        or plan["state"] != "prepared"
        or step["state"] != "pending"
        or not step["needs_publication"]
        or not step.get("working_path")
        or step.get("result")
        or not plan["nodes"][root]["identity"]["item_number"].startswith("A")
        or any(plan["steps"][p]["state"] != "complete" for p in plan["order"] if p != root)
    ):
        return False
    staged = ws.binding(step["working_path"], plan["server_url"], False)
    source = ws.binding(root, plan["server_url"], False)
    if (
        staged["root"] != source["root"]
        or not staged["entry"].get("publication_staging")
        or staged["entry"].get("revision_id") != source["entry"]["revision_id"]
    ):
        return False
    for directory in (staged["directory"], source["directory"]):
        for name in ("part-checkin.json", "frame-publication.json", "drawing-publication.json"):
            if ws._safe_path(directory, name).exists():
                return False
    return True


def archive_unsent_root(client, plan, actor):
    root = plan["root"]
    bound = ws.binding(root, client.base_url, False)
    with ws.locked(bound["root"], client.base_url):
        current = graph.prepare_publication(client, {}, root, actor, False)
        if current != plan or not can_review_unsent_root(current):
            raise ws.WorkspaceError(
                "Publication changed. Resume Upload All before reviewing again."
            )
        archive = ws._safe_path(
            bound["root"],
            ".forgepdm/graph-operations/" + str(UUID(plan["operation_id"])) + "/unsent-root.json",
        )
        if archive.exists():
            raise ws.WorkspaceError("A recovery archive already exists. Preserve both records.")
        Path(current["journal"]).rename(archive)


def publish(c, client, document, checkin):
    root = document.FileName
    actor = c.Session.user["id"]
    bound = ws.binding(root, client.base_url, False)
    cache.claim(bound["root"], client.base_url, actor)
    journal = ws._safe_path(bound["directory"], "graph-publication.json")
    plan = None
    if journal.exists() and json.loads(journal.read_text())["state"] != "complete":
        plan = yield Request(
            "Recovering reviewed assembly operation…",
            graph.prepare_publication,
            (client, {}, root, actor, checkin),
        )
        if can_review_unsent_root(plan):
            decision = c.ask_choice(
                "Resume Upload All",
                "The assembly upload has not been sent. Keep completed component uploads and "
                "resume the saved operation, or archive the unsent step and review current files again?",
                ["Resume saved upload", "Review current files", "Cancel"],
                "Resume saved upload",
            )
            if decision == "Review current files":
                c._guard_managed_session(client, actor)
                yield Request(
                    "Archiving unsent assembly step…", archive_unsent_root, (client, plan, actor)
                )
                plan = None
            elif decision != "Resume saved upload":
                return
    if plan is None:
        yield from recompute_for_publication(client, document)
        nodes, dirty = live_graph(document)
        rows = yield Request(
            "Reviewing assembly checkouts and dependencies…",
            review,
            (client, nodes, root, dirty, actor, checkin),
        )
        message = describe(rows, nodes, checkin)
        if not message:
            c.information("ForgePDM", "All components are current.")
            return
        if (
            c.ask_choice(
                "Check In All" if checkin else "Upload All", message, ["Continue", "Cancel"]
            )
            != "Continue"
        ):
            return
        if live_graph(document) != (nodes, dirty):
            raise ws.WorkspaceError("Assembly changed during review")
        for path, row in rows.items():
            if row["publish"] and not row["lease"]:
                row["lease"] = yield Request(
                    "Acquiring reviewed checkout…",
                    client.acquire_checkout,
                    (nodes[path]["identity"]["revision_id"],),
                    mutates=True,
                    cancellable=False,
                )
        confirmed = yield Request(
            "Rechecking reviewed publication scope…",
            review,
            (client, nodes, root, dirty, actor, checkin),
        )
        if confirmed != rows:
            raise ws.WorkspaceError(
                "Checkout, publication scope or server state changed; review again"
            )
        c._guard_managed_session(client, actor)
        if live_graph(document) != (nodes, dirty):
            raise ws.WorkspaceError("Assembly changed during checkout; review again")
        for doc in cad.dependency_documents(document):
            if doc.FileName in dirty:
                c.tree_observer.allow_edit(doc, rows[doc.FileName]["lease"], client, c.Session.user)
                if getattr(doc.getObject("ForgePDM_Metadata"), "ItemNumber", "").startswith("A"):
                    from . import automatic_bom

                    c.tree_labels.refresh(doc)
                    automatic_bom.assign_array_ids(doc)
                with cad.active_recompute_document(doc):
                    c._save_document(doc)
        nodes = cad.capture_graph(document)
        plan = yield Request(
            "Freezing reviewed assembly files…",
            graph.prepare_publication,
            (client, nodes, root, actor, checkin, rows),
        )
    try:
        for path in plan["order"]:
            step = plan["steps"][path]
            if step["state"] == "complete":
                continue
            c._guard_managed_session(client, actor)
            yield from publish_node(c, client, plan, path)
    except Exception as error:
        done = [
            plan["nodes"][p]["identity"]["item_number"]
            for p in plan["order"]
            if plan["steps"][p]["state"] == "complete"
        ]
        raise ws.WorkspaceError(
            "Completed: {}. Retry the same operation to resume. {}".format(
                ", ".join(done) or "none", error
            )
        ) from error
    finally:
        c.FreeCAD.setActiveDocument(document.Name)
    graph.acknowledge_graph(plan)
    from . import automatic_bom

    messages = [
        "{} — {}".format(plan["nodes"][path]["identity"]["item_number"], message)
        for path in plan["order"]
        if (
            message := automatic_bom.message(
                (plan["steps"][path].get("result") or {}).get("automatic_bom")
            )
        )
    ]
    c.information("ForgePDM", "\n".join(["Assembly operation completed.", *messages]))


def settle_staged_child(c, client, doc, path):
    """Settle restore-time TechDraw touches only on a freshly opened staging copy."""
    if not cad.document_modified(doc):
        return
    entry = ws.binding(path, client.base_url)["entry"]
    if not entry.get("publication_staging") or doc.FileName != path:
        raise ws.WorkspaceError("Unexpected dependency outside publication staging")
    with cad.active_recompute_document(doc):
        cad.recompute_for_save(doc)
    if (
        doc.FileName != path
        or doc.HasPendingTransaction
        or doc.UndoNames
        or doc.isTouched()
        or any("Invalid" in obj.State or "Error" in obj.State for obj in doc.Objects)
        or ws.digest(path)[0] != entry["working_hash"]
    ):
        raise ws.WorkspaceError(
            "The staged dependency changed or failed to recompute. Its saved file was preserved."
        )
    cache.require_identity(doc.getObject("ForgePDM_Metadata"), entry)
    c.FreeCADGui.getDocument(doc.Name).Modified = False


def publish_node(c, client, plan, path):
    from . import automatic_bom

    step = plan["steps"][path]
    node = plan["nodes"][path]
    rid = node["identity"]["revision_id"]
    # Staged, exact child files remain available for replay, including unchanged children.
    staged = yield Request(
        "Preparing frozen component…", graph.stage_publication, (client, plan, path)
    )
    if not step["needs_publication"]:
        for member in step.get("member_releases", []):
            yield Request(
                "Releasing enrolled member checkout…",
                release_unchanged,
                (client, member["revision_id"], member),
                mutates=True,
                cancellable=False,
            )
            c.tree_observer.revoke_revision(member["revision_id"])
        if step.get("release"):
            yield Request(
                "Releasing unchanged checkout…",
                release_unchanged,
                (client, rid, step["release"]),
                mutates=True,
                cancellable=False,
            )
            c.tree_observer.revoke_revision(rid)
        if plan["checkin"] and step["published_source"].get("frame_operation_id"):
            # The previous receipt enrolled the leases just closed by this graph.
            # Keep the exact member manifest for the next editing session.
            value = ws.binding(path, client.base_url, False)
            with ws.locked(value["root"], client.base_url):
                if (
                    value["entry"].get("frame_operation_id")
                    == step["published_source"]["frame_operation_id"]
                ):
                    value["entry"].pop("frame_operation_id")
                    ws._atomic_json(value["directory"] / ws.MANIFEST, value["ledger"])
        step.update(state="complete", published_path=staged)
        save_state(plan)
        return
    if step["state"] != "published":
        recovered = yield Request(
            "Resolving frozen publication…", graph.recover_step, (client, plan, path), mutates=True
        )
        if recovered is None:
            owned = []
            try:
                loaded = {d.FileName: d for d in c.FreeCAD.listDocuments().values()}
                for child in graph.publication_order(plan["nodes"], path):
                    source = staged if child == path else plan["steps"][child]["published_path"]
                    if source not in loaded:
                        loaded[source] = c.FreeCAD.openDocument(source, True)
                        owned.append(loaded[source])
                    else:
                        raise ws.WorkspaceError(
                            "Close the open publication staging document before retrying. Preserve any edits separately."
                        )
                for dependency in owned[:-1]:
                    settle_staged_child(c, client, dependency, dependency.FileName)
                doc = loaded[staged]
                if frame_workflow.is_frame(doc):
                    yield from publish_frame(c, client, doc, plan, path)
                else:
                    yield from c._authorize_tree_labels(client, doc, allow_staging=True)
                    yield from c._refresh_automatic_balloons(doc, allow_staging=True)
                    if getattr(doc.getObject("ForgePDM_Metadata"), "ItemNumber", "").startswith(
                        "A"
                    ):
                        c.tree_labels.refresh(doc)
                        automatic_bom.assign_array_ids(doc)
                    with cad.active_recompute_document(doc):
                        c._save_document(doc)
                    refs = cad.capture(doc)
                    candidate = yield from automatic_bom.prepare(client, doc)
                    drawings = yield from c._prepare_automatic_drawings(client, doc, refs)
                    preview = c.thumbnail_render.optional(doc)
                    yield Request(
                        "Publishing " + node["identity"]["item_number"] + "…",
                        graph.publish_step,
                        (client, plan, path, refs, preview, drawings),
                        kwargs={"bom_candidate": candidate} if candidate is not None else {},
                        mutates=True,
                        cancellable=False,
                    )
            finally:
                for dependency in reversed(owned):
                    c.FreeCAD.closeDocument(dependency.Name)
    if plan["checkin"]:
        c.tree_observer.revoke_revision(rid)
    graph.record_published_configuration(client, plan, path, staged)


def publish_frame(c, client, doc, plan, path):
    step = plan["steps"][path]
    frame_journal = Path(doc.FileName).parent / frame_transfer.JOURNAL
    if frame_journal.exists() and json.loads(frame_journal.read_text())["state"] == "acknowledged":
        result = json.loads(frame_journal.read_text())["result"]
    else:
        result = yield from frame_workflow.workflow(
            c, doc, keep_checkout=not plan["checkin"], graph_checkout=step["checkout"]
        )
    if result is None:
        raise ws.WorkspaceError("Frame review cancelled")
    origin = ws.binding(path, client.base_url, False)
    staged = ws.binding(doc.FileName, client.base_url, False)
    origin["entry"].update(
        frame_members=staged["entry"]["frame_members"], frame_operation_id=result["operation_id"]
    )
    ws._atomic_json(origin["directory"] / ws.MANIFEST, origin["ledger"])
    graph._record_published_step(
        client,
        plan,
        path,
        result["frame"],
        json.loads(frame_journal.read_text())["intent"]["references"],
    )
    # Reflect generated frame member identities in the live master only while its
    # reviewed geometry is still current. Later local edits stay independently dirty.
    original = next((d for d in c.FreeCAD.listDocuments().values() if d.FileName == path), None)
    if (
        original is not None
        and not cad.document_modified(original)
        and ws.digest(path)[0] == step["hash"]
    ):
        from . import frameforge

        identities = {
            obj.Name: frameforge.identity(obj)
            for obj in doc.Objects
            if getattr(obj, frameforge.IDENTITY, "")
        }
        frameforge.apply_identities(original, identities)
        metadata = c._require_metadata(doc)
        c._set_metadata(
            original,
            **{
                k: getattr(metadata, k)
                for k in ("PDMFrameGroups", "PDMFrameGrouping")
                if hasattr(metadata, k)
            },
        )
        frameforge.restore_manifest(original, result["manifest"])
        c._save_document(original)
        cache.finish(Path(path), client.base_url)


def cancel(c, client, document, *, all_components):
    root = document.FileName
    actor = c.Session.user["id"]
    bound = ws.binding(root, client.base_url, False)
    cache.claim(bound["root"], client.base_url, actor)
    journal = ws._safe_path(bound["directory"], "cancel-scope.json")
    previous = json.loads(journal.read_text()) if journal.exists() else {}
    if previous and previous["state"] != "complete":
        plan = previous
        if (plan["actor"], plan["all"], plan["root"]) != (actor, all_components, root):
            raise ws.WorkspaceError("Resume the original cancellation scope")
    else:
        docs = cad.dependency_documents(document) if all_components else [document]
        steps = {}
        for doc in docs:
            value = ws.binding(doc.FileName, client.base_url, False)
            if value["root"] != bound["root"] or not cache.is_cached(doc.FileName, client.base_url):
                raise ws.WorkspaceError(
                    "Open the assembly from one working cache before cancellation"
                )
            rid = value["entry"]["revision_id"]
            if all_components:
                members = yield Request(
                    "Checking enrolled frame members…",
                    held_members,
                    (client, value["entry"], actor),
                )
                for member in members:
                    member_rid = member["revision_id"]
                    member_path = cache.path_for(bound["root"], member_rid)
                    status = yield Request(
                        "Reviewing frame member snapshot…", client.revision_status, ([member_rid],)
                    )
                    summary = status["items"][0]
                    pin = summary.get("latest_snapshot")
                    if not pin:
                        raise ws.WorkspaceError("Missing uploaded frame member " + member_rid)
                    steps[str(member_path)] = dict(
                        revision=member_rid,
                        label=summary["item_number"],
                        lease=member,
                        pin=pin,
                        state="pending",
                        remote_only=not member_path.exists(),
                        operation_id=str(uuid4()),
                    )
            lease = yield Request("Checking checkout…", client.get_checkout, (rid,))
            if not lease or lease["user_id"] != actor:
                continue
            cache.pending(value["directory"], cancelling=True)
            status = yield Request(
                "Checking restoration snapshot…", client.revision_status, ([rid],)
            )
            pin = status["items"][0].get("latest_snapshot")
            if not pin:
                raise ws.WorkspaceError("No published CAD to restore for " + doc.Label)
            steps[doc.FileName] = dict(
                revision=rid, label=doc.Label, lease=lease, pin=pin, state="pending"
            )
        if not steps:
            c.information("ForgePDM", "You have no checkouts in this selection.")
            return
        affected = [
            d
            for d in c.FreeCAD.listDocuments().values()
            if any(k.FileName in steps for k in cad.dependency_documents(d))
        ]
        labels = ", ".join(step["label"] for step in steps.values())
        parents = [d.Label for d in affected if d.FileName not in steps]
        if (
            c.ask_choice(
                "Cancel Check Out All" if all_components else "Cancel Check Out",
                "Discard unpublished edits and release checkout for "
                + labels
                + ("\nLinked parents: " + ", ".join(parents) if parents else ""),
                ["Keep editing", "Discard and release"],
                "Keep editing",
            )
            != "Discard and release"
        ):
            return
        recovery = bound["root"] / ".forgepdm/recovery" / uuid4().hex
        recovery.mkdir(parents=True)
        for doc in affected:
            if doc.FileName not in steps and cad.document_modified(doc):
                raise ws.WorkspaceError("Resolve open parent edits before cancelling: " + doc.Label)
            backup = recovery / (doc.Name + ".FCStd")
            doc.saveCopy(str(backup))
            ws.rebase_recovery(doc.FileName, backup, cad.capture(doc, allow_modified=True))
        plan = dict(
            state="prepared",
            actor=actor,
            root=root,
            all=all_components,
            steps=steps,
            recovery=str(recovery),
            journal=str(journal),
        )
        save_state(plan)
    for path, step in plan["steps"].items():
        if step["state"] == "complete":
            continue
        c._guard_managed_session(client, actor)
        rid = step["revision"]
        if step.get("remote_only"):
            if Path(path).exists():
                raise ws.WorkspaceError(
                    "Frame member entered the working cache during cancellation; review its local file"
                )
            payload = dict(
                operation_id=step["operation_id"],
                expected_checkout_id=step["lease"]["id"],
                expected_checkout_version=step["lease"]["version"],
                dataset_id=step["pin"]["dataset_id"],
                file_id=step["pin"]["file_id"],
            )
            yield Request(
                "Cancelling enrolled frame member checkout…",
                checkout_cancel.release,
                (client, dict(revision_id=rid, payload=payload)),
                mutates=True,
                cancellable=False,
            )
            step["state"] = "complete"
            save_state(plan)
            continue
        intent = step.get("intent")
        if intent is None:
            intent = yield Request(
                "Preparing fenced cancellation…",
                checkout_cancel.prepare,
                (client, path, rid, actor),
                {"expected": step["lease"]},
            )
            if (step["lease"]["id"], step["lease"]["version"], step["pin"]["file_id"]) != (
                intent["payload"]["expected_checkout_id"],
                intent["payload"]["expected_checkout_version"],
                intent["payload"]["file_id"],
            ):
                raise ws.WorkspaceError("Checkout or restore snapshot changed during cancellation")
            step["intent"] = intent
            save_state(plan)
        if intent["state"] == "prepared":
            lease = yield Request("Rechecking reviewed checkout…", client.get_checkout, (rid,))
            if not lease or (lease["id"], lease["version"]) != (
                step["lease"]["id"],
                step["lease"]["version"],
            ):
                raise ws.WorkspaceError("Checkout changed before restoration")
            yield from cache.open_revision(
                c,
                client,
                bound["root"],
                rid,
                restore=step["pin"],
                activate=False,
                discard_paths={p for p, s in plan["steps"].items() if s["state"] != "complete"},
            )
            intent = checkout_cancel.record(client, path, intent, "restored")
            step["intent"] = intent
            save_state(plan)
        yield Request(
            "Releasing restored checkout…",
            checkout_cancel.release,
            (client, intent),
            mutates=True,
            cancellable=False,
        )
        c.tree_observer.revoke_revision(rid)
        checkout_cancel.record(client, path, intent, "complete")
        step["state"] = "complete"
        save_state(plan)
    plan["state"] = "complete"
    save_state(plan)
    c.FreeCAD.setActiveDocument(document.Name)
    c.information(
        "ForgePDM",
        "Restored uploaded CAD and released the reviewed checkouts. Linked components use their current working files. Recovery copies: "
        + plan["recovery"],
    )
