"""GUI-thread frame review/staging; all HTTP and transfer work yields Requests."""

import shutil
from pathlib import Path
from uuid import uuid4

from . import cad, frameforge as ff, frame_transfer, workspace as ws
from .jobs import Request
from .session import Session

_REVIEW_CHOICES = {}


def is_frame(document):
    metadata = document.getObject("ForgePDM_Metadata")
    return bool(getattr(metadata, ff.MANIFEST, "")) or any(
        type(getattr(obj, "Proxy", None)).__module__.startswith("freecad.frameforge.")
        for obj in document.Objects
    )


def choose_revision(c, client, series, title):
    item = yield from c._select_record(
        title,
        "Choose an item",
        client.search_items,
        lambda row: row["number"] + " — " + row.get("name", ""),
        kwargs={"number_series": series},
    )
    if item is None:
        return None
    revision = yield from c._select_record(
        title,
        "Choose the exact revision",
        client.list_revisions,
        lambda row: "Revision " + row["label"] + " — " + row["lifecycle_state"],
        args=(item["id"],),
    )
    return revision


def workflow(c, document, *, keep_checkout, force_review=False):
    client = Session.require_client()
    meta = c._require_metadata(document)
    name, rid, path = document.Name, meta.RevisionId, document.FileName
    actor = (Session.user or {}).get("id")

    def guard():
        current = c._guard_document(name, rid)
        if (
            Session.client is not client
            or (Session.user or {}).get("id") != actor
            or current.FileName != path
        ):
            raise ws.WorkspaceError(
                "Frame document or authenticated session changed during publication"
            )
        return current

    capability = yield Request(
        "Checking FrameForge publication support…", client.frame_capabilities
    )
    if not capability.get("atomic_frame_members") or capability.get("adapter") != ff.VERSION:
        raise ws.WorkspaceError("Update the ForgePDM backend for atomic FrameForge publication")
    if not capability.get("inherit_master_project"):
        raise ws.WorkspaceError("Update the ForgePDM backend to inherit the frame master's project")
    pending = yield Request(
        "Checking interrupted frame publication…",
        frame_transfer.pending,
        (client, path, actor, rid),
    )
    if pending:
        result = yield Request(
            "Resuming frozen frame publication…",
            frame_transfer.resume,
            (client, path, actor, rid),
            mutates=True,
            cancellable=False,
        )
        guard()
        yield Request(
            "Acknowledging recovered frame publication…",
            frame_transfer.acknowledge,
            (client, path, actor, rid),
            cancellable=False,
        )
        c.information(
            "ForgePDM",
            "The previous frame publication was confirmed. Current local edits were preserved.",
        )
        if not pending["intent"]["keep_checkout"]:
            c.tree_observer.revoke_revision(rid)
        _REVIEW_CHOICES.pop((client.base_url, actor, rid, path), None)
        return result
    if not meta.ItemNumber.startswith("A"):
        raise ws.WorkspaceError("A FrameForge master must be a managed A-item")
    yield from c._editable(client, meta)
    checkout = yield from c._authorize_tree_labels(client, document)
    report = ff.inspect(document)
    if not report["members"]:
        raise ws.WorkspaceError(
            "No supported FrameForge finished members were found; verify the workbench is installed"
        )
    try:
        identities = ff.identity_plan(document, report)
    except ws.WorkspaceError as error:
        allowed = {row["object_name"] for row in report["members"]}
        selection = [
            obj
            for obj in c.FreeCADGui.Selection.getSelection()
            if obj.Document is document and obj.Name in allowed
        ]
        if not selection or not any(word in str(error).lower() for word in ("copied", "grouped")):
            raise ws.WorkspaceError(
                str(error)
                + ". Select the copied member occurrences and run Synchronize FrameForge Members to reconcile them"
            ) from error
        if (
            c.ask_choice(
                "Reconcile copied frame members",
                "Assign independent identities to the selected copied members? Existing published parts remain preserved.",
                ["Assign new identities", "Cancel"],
                "Cancel",
            )
            != "Assign new identities"
        ):
            return None
        yield from c._authorize_tree_labels(client, document)
        replacements = {}
        for obj in selection:
            target = getattr(obj, "LinkedObject", None) if obj.TypeId == "App::Link" else None
            member_id = (
                (ff.identity(target) or {})["member_id"]
                if target is not None and ff.identity(target)
                else str(uuid4())
            )
            replacements[obj.Name] = dict(format=1, member_id=member_id, occurrence_id=str(uuid4()))
        document.openTransaction("Reconcile copied FrameForge members")
        try:
            ff.apply_identities(document, replacements)
            document.commitTransaction()
        except BaseException:
            document.abortTransaction()
            raise
        identities = ff.identity_plan(document, report)
    members = {}
    for row in report["members"]:
        obj = document.getObject(row["object_name"])
        value = identities[obj.Name]
        member = members.setdefault(
            value["member_id"], dict(member_id=value["member_id"], row=row, occurrences=[])
        )
        matrix = (
            obj.getGlobalPlacement().toMatrix()
            if hasattr(obj, "getGlobalPlacement")
            else obj.Placement.toMatrix()
        )
        member["occurrences"].append(
            dict(
                occurrence_id=value["occurrence_id"],
                object_name=obj.Name,
                feature_name=row["feature_name"],
                placement=list(matrix.A),
            )
        )
    old = ff.manifest(document)
    if not capability.get("atomic_member_checkouts"):
        raise ws.WorkspaceError("Update the ForgePDM backend for consolidated frame publication")
    from . import frame_plan
    from .frameforge_ui import FrameForgeMapping

    previous = {m["member_id"]: m for m in old["members"]} if old else {}
    states = yield Request(
        "Checking frame member states…",
        client.frame_preflight,
        (rid, [m["target_revision_id"] for m in previous.values()]),
    )
    planned = frame_plan.plan(list(members.values()), previous, states, actor)
    removed = [m for mid, m in previous.items() if mid not in members]
    choices = frame_plan.choices(planned)
    cache_key = (client.base_url, actor, rid, path)
    signature = repr((report, old))
    cached = _REVIEW_CHOICES.get(cache_key)
    if force_review or removed or cached or any(p["status"] != "Unchanged" for p in planned):
        dialog = FrameForgeMapping(
            c._main_window(),
            list(members.values()),
            previous,
            planned=planned,
            removed=removed,
            action="Synchronize" if force_review else "Upload" if keep_checkout else "Check In",
        )
        if cached and cached[0] == signature:
            for widgets, saved in zip(dialog.rows, cached[1]):
                _, description, target, material, _ = widgets
                description.setText(saved["description"])
                for widget, key in ((target, "target"), (material, "material")):
                    index = widget.findData(saved[key])
                    if index >= 0:
                        widget.setCurrentIndex(index)
        try:
            if not c.execute_dialog(dialog):
                return None
            choices = dialog.choices()
            _REVIEW_CHOICES[cache_key] = (signature, choices)
        finally:
            dialog.deleteLater()
    selected = []
    material_choices = {}
    resolved_groups = {}
    for choice in choices:
        member = choice["member"]
        if choice["target"].startswith("group:"):
            leader = resolved_groups[choice["target"].split(":", 1)[1]]
            a, b = member["row"], leader["fabrication"]
            keys = (
                "geometry_hash",
                "family",
                "size",
                "finished_length_mm",
                "cut_angle_a",
                "cut_angle_b",
                "has_cutout",
                "finished_volume_mm3",
            )
            if not a.get("geometry_hash") or any(a.get(k) != b.get(k) for k in keys):
                raise ws.WorkspaceError(
                    "Only members with identical finished geometry and fabrication data can share a part"
                )
            for occurrence in member["occurrences"]:
                identities[occurrence["object_name"]]["member_id"] = leader["member_id"]
            leader["occurrences"].extend(member["occurrences"])
            resolved_groups[member["member_id"]] = leader
            continue
        target = None
        reuse_data = choice["previous"] if choice["target"] == "reuse" else None
        next_revision = choice["target"] == "next"
        if choice["target"] in ("mapped", "next", "reuse"):
            target = choice["previous"]["target_revision_id"]
        elif choice["target"] == "select":
            revision = yield from choose_revision(c, client, "P", "Frame member part")
            if revision is None:
                return None
            target = revision["id"]
            modes = (
                ["Reuse exact published member", "Create next revision", "Cancel"]
                if revision["lifecycle_state"] == "released"
                else ["Publish changed geometry", "Reuse exact published member", "Cancel"]
            )
            selected_mode = c.ask_choice(
                "Frame member revision",
                "Choose how this member uses the selected P revision.",
                modes,
                "Cancel",
            )
            if selected_mode is None or selected_mode == "Cancel":
                return None
            next_revision = selected_mode == "Create next revision"
            if selected_mode == "Reuse exact published member":
                snapshot = yield from c._choose_native_snapshot(client, target)
                if snapshot is None:
                    return None
                reuse_data = yield Request(
                    "Inspecting pinned member evidence…",
                    client.frame_member_evidence,
                    (snapshot[0]["id"],),
                )
                if reuse_data is None:
                    raise ws.WorkspaceError(
                        "The selected snapshot is not a published FrameForge member; choose a part revision to update instead"
                    )
        data = dict(
            member_id=member["member_id"],
            occurrences=member["occurrences"],
            description=choice["description"],
            target_revision_id=target,
            next_revision=next_revision,
            reuse=reuse_data is not None,
            target_dataset_id=reuse_data["target_dataset_id"] if reuse_data else None,
            target_file_id=reuse_data["target_file_id"] if reuse_data else None,
            material_revision_id=None,
            material_token=None,
            keep_material_snapshot=choice["material"] == "keep"
            and choice["target"] in ("mapped", "next"),
            expected_checkout_id=None,
            expected_checkout_version=None,
            expected_description_token=None,
            acquire_checkout=False,
            expected_native_dataset_id=None,
            volume_mm3=member["row"]["finished_volume_mm3"],
            fabrication=member["row"],
        )
        if not data["description"]:
            raise ws.WorkspaceError("Every fabricated part requires a description")
        if target:
            state = states.get(target)
            if state is None:
                fresh = yield Request(
                    "Checking selected member…", client.frame_preflight, (rid, [target])
                )
                state = fresh[target]
            revision = state
            data["expected_description_token"] = state["description"]["token"]
            data["expected_native_dataset_id"] = state["native_dataset_id"]
            if next_revision and revision["lifecycle_state"] != "released":
                raise ws.WorkspaceError(
                    "Create Next Revision requires a Released member; choose the Working revision for an upload"
                )
            if not next_revision and not data["reuse"]:
                if state["lifecycle_state"] != "working":
                    raise ws.WorkspaceError(
                        "A changed Released member requires Create Next Revision"
                    )
                lease = state["checkout"]
                if lease and lease["user_id"] != actor:
                    raise ws.WorkspaceError(
                        "Member {} is checked out by another user until {}".format(
                            target, lease["expires_at"]
                        )
                    )
                data.update(
                    acquire_checkout=lease is None,
                    expected_native_dataset_id=state["native_dataset_id"],
                    expected_description_token=state["description"]["token"],
                    expected_checkout_id=lease["id"] if lease else None,
                    expected_checkout_version=lease["version"] if lease else None,
                )
        if reuse_data:
            data["material_revision_id"] = reuse_data["material_revision_id"]
        elif choice["material"] == "keep":
            data["material_revision_id"] = choice["previous"]["material_revision_id"]
        elif choice["material"] == "select":
            group = choice.get("material_group")
            material = material_choices.get(group) if group is not None else None
            if material is None:
                material = yield from choose_revision(c, client, "M", "Frame member material")
            if material is None:
                return None
            if group is not None:
                material_choices[group] = material
            data["material_revision_id"] = material["id"]
        if data["material_revision_id"]:
            material = yield Request(
                "Freezing selected material description…",
                client.get_description,
                (data["material_revision_id"],),
            )
            data["material_token"] = material["token"]
        selected.append(data)
        resolved_groups[member["member_id"]] = data
    from . import automatic_drawings

    if (
        automatic_drawings.enabled(document)
        and old
        and any(getattr(obj, "PDMTableData", "") for obj in document.Objects)
    ):
        old_targets = {m["member_id"]: m["target_revision_id"] for m in old["members"]}
        if any(
            m["next_revision"] or m["target_revision_id"] != old_targets.get(m["member_id"])
            for m in selected
        ):
            raise ws.WorkspaceError(
                "Frame member identities will change. Disable Automatic Drawing PDFs for the initial member publication, review the engineering BOM and drawing table, then enable PDFs and publish again"
            )
    document = guard()
    if ff.inspect(document) != report:
        raise ws.WorkspaceError("Frame geometry changed during review; review again")
    checkout = yield from c._authorize_tree_labels(client, document)
    if ff.inspect(document) != report:
        raise ws.WorkspaceError("Frame geometry changed before synchronization")
    document.openTransaction("Synchronize FrameForge member identities")
    try:
        ff.apply_identities(document, identities)
        meta = c._require_metadata(document)
        registry = {
            data["member_id"]: sorted({o["feature_name"] for o in data["occurrences"]})
            for data in selected
        }
        if "PDMFrameGroups" not in meta.PropertiesList:
            meta.addProperty("App::PropertyString", "PDMFrameGroups", "ForgePDM")
        meta.PDMFrameGroups = __import__("json").dumps(registry, sort_keys=True)
        document.commitTransaction()
    except BaseException:
        document.abortTransaction()
        raise
    if not (yield from c._associate_fasteners(client, document)):
        return None
    yield from c._prepare_description(client, document, meta)
    c.tree_labels.refresh(document)
    yield from c._refresh_automatic_balloons(document)
    c._save_document(document)
    source_hash = ws.digest(document.FileName)[0]
    saved_report = ff.inspect(document)
    for previous, saved in zip(report["members"], saved_report["members"]):
        if any(
            previous.get(k) != saved.get(k)
            for k in (
                "object_name",
                "feature_name",
                "geometry_hash",
                "finished_length_mm",
                "finished_volume_mm3",
                "placement",
            )
        ):
            raise ws.WorkspaceError("Frame geometry changed while saving; review again")
    current_rows = {row["object_name"]: row for row in saved_report["members"]}
    binding = ws.binding(document.FileName, client.base_url, require_uploaded=False)
    directory = binding["root"] / ".forgepdm/uploads" / str(uuid4())
    directory.mkdir(parents=True)
    (directory / "members").mkdir()
    shutil.copyfile(document.FileName, directory / "frame.FCStd")
    if ws.digest(directory / "frame.FCStd")[0] != source_hash:
        raise ws.WorkspaceError("Frame source changed while freezing publication")
    previews = {}
    for member in selected:
        row = current_rows[member["occurrences"][0]["object_name"]]
        staged = ff.stage_member(
            document,
            row,
            directory / "members" / (member["member_id"] + ".FCStd"),
            source_hash,
            preview=not member.get("reuse", False),
        )
        captured = staged.get("model_preview")
        if captured:
            raw, nodes = captured
            child = directory / ("preview-" + member["member_id"])
            child.mkdir()
            (child / "model-preview.glb").write_bytes(raw)
            previews[member["member_id"]] = dict(
                content_hash=ws.digest(child / "model-preview.glb")[0], nodes=nodes
            )
        elif staged.get("model_preview_warning"):
            c.FreeCAD.Console.PrintWarning(staged["model_preview_warning"] + "\n")
        member.update(
            content_hash=staged["content_hash"],
            byte_size=staged["byte_size"],
            fabrication=row,
            volume_mm3=row["finished_volume_mm3"],
        )
    references = cad.capture(document)
    bound = yield Request(
        "Freezing external frame reference pins…", ws.bind_references, (client, references)
    )
    drawings = yield from c._prepare_automatic_drawings(client, document, references)
    drawing_pages = None
    if drawings is not None:
        # Automatic drawing staging uses its existing immutable page intent.
        drawing_pages = drawings["pages"]
        from zipfile import ZipFile, ZIP_STORED

        with ZipFile(directory / "drawings.zip", "x", compression=ZIP_STORED) as archive:
            for i, page in enumerate(drawing_pages, 1):
                filename = "page_{:04d}.pdf".format(i)
                pdf = Path(drawings["directory"]) / filename
                if ws.digest(pdf) != (page["content_hash"], page["byte_size"]):
                    raise ws.WorkspaceError("Frozen drawing PDF changed")
                archive.write(pdf, filename)
    document = guard()
    if cad.document_modified(document) or ws.digest(document.FileName)[0] != source_hash:
        raise ws.WorkspaceError(
            "Frame changed while preparing publication; no bundle was submitted"
        )
    intent = dict(
        format=2,
        previous_operation_id=binding["entry"].get("frame_operation_id"),
        adapter=ff.VERSION,
        operation_id=str(uuid4()),
        expected_checkout_id=checkout["id"],
        expected_checkout_version=checkout["version"],
        content_hash=source_hash,
        byte_size=ws.digest(directory / "frame.FCStd")[1],
        keep_checkout=keep_checkout,
        members=selected,
        references=[{k: v for k, v in row.items() if k != "target_path"} for row in bound],
        drawing_pages=drawing_pages,
    )
    # Optional derivatives are frozen beside the exact frame bundle for replay.
    from . import model_preview
    import json

    try:
        captured = model_preview.capture(document)
        if captured:
            raw, nodes = captured
            (directory / "model-preview.glb").write_bytes(raw)
            previews["frame"] = dict(
                content_hash=ws.digest(directory / "model-preview.glb")[0], nodes=nodes
            )
    except Exception:
        c.FreeCAD.Console.PrintWarning(
            "3D preview generation failed; frame publication will continue.\n"
        )
    (directory / "model-previews.json").write_text(json.dumps(previews))
    yield Request(
        "Recording frozen frame publication…",
        frame_transfer.freeze,
        (client, document.FileName, actor, rid, intent, str(directory)),
        cancellable=False,
    )
    result = yield Request(
        "Publishing frame and members atomically…",
        frame_transfer.resume,
        (client, document.FileName, actor, rid),
        mutates=True,
        cancellable=False,
    )
    guard()
    if result.get("model_preview_warning"):
        c.warning("ForgePDM", result["model_preview_warning"])
    yield Request(
        "Acknowledging frame publication…",
        frame_transfer.acknowledge,
        (client, document.FileName, actor, rid),
        cancellable=False,
    )
    if not keep_checkout:
        c.tree_observer.revoke_revision(rid)
    _REVIEW_CHOICES.pop(cache_key, None)
    c.information(
        "ForgePDM",
        "Frame and {} fabricated member part(s) published. Review engineering BOM synchronization separately.".format(
            len(selected)
        ),
    )
    return result
