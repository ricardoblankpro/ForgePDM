"""GUI-thread frame review/staging; all HTTP and transfer work yields Requests."""

import shutil
from pathlib import Path
from uuid import uuid4

from . import cad, frameforge as ff, frame_transfer, workspace as ws
from .jobs import Request
from .session import Session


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


def _grouped_choices(
    c,
    client,
    document,
    report,
    identities,
    previous,
    states,
    actor,
    *,
    force_review,
    keep_checkout,
    removed,
):
    import json
    from . import frame_geometry, frame_grouping, frame_plan
    from .frameforge_ui import FrameForgeMapping

    binding = ws.binding(document.FileName, client.base_url, require_uploaded=False)
    cache = binding["root"] / ".forgepdm/frame-comparisons"
    cache.mkdir(parents=True, exist_ok=True)
    paths, published = {}, {}
    for mid, old in previous.items():
        path = cache / (old["target_file_id"] + ".FCStd")
        if not path.is_file() or ws.digest(path) != (old["content_hash"], old["byte_size"]):
            yield Request(
                "Verifying exact published member geometry…",
                client.download_file,
                (old["target_file_id"], str(path), old["content_hash"], old["byte_size"]),
            )
        published[mid] = frame_geometry.snapshot_shape(path)
        paths[mid] = path
    meta = c._require_metadata(document)
    decisions = json.loads(getattr(meta, "PDMFrameGrouping", "{}"))
    proposals = frame_grouping.Proposals(
        document, report, identities, previous, published, decisions
    )
    proposals.paths = paths
    remembered = {}
    while True:
        groups, unresolved = proposals.build()
        if unresolved:
            for mid, partitions in unresolved:
                labels = [
                    "Retain {} for {} ({})".format(
                        previous[mid]["item_number"],
                        p[0]["row"]["label"],
                        p[0]["row"]["object_name"],
                    )
                    for p in partitions
                ]
                answer = c.ask_choice(
                    "Choose the subset retaining the P-item",
                    "Every subset differs from the published part. Choose the subset that retains its identity; the others become new P-items.",
                    labels + ["Cancel"],
                    "Cancel",
                )
                if answer not in labels:
                    return None
                proposals.retain[mid] = partitions[labels.index(answer)][0]["occurrence_id"]
            continue
        for group in groups:
            group["resolved_material"] = proposals._material(group["atoms"][0])
            old = previous.get(group["member_id"])
            group["material_changed"] = bool(
                old and group["resolved_material"] != proposals._old_material(old)
            )
        removed = [m for mid, m in previous.items() if mid not in {g["member_id"] for g in groups}]
        planned = frame_plan.plan(groups, previous, states, actor)
        choices = frame_plan.choices(planned)
        show = force_review or removed or any(p["status"] != "Unchanged" for p in planned)
        if show:
            dialog = FrameForgeMapping(
                c._main_window(),
                groups,
                previous,
                planned=planned,
                removed=removed,
                action="Synchronize" if force_review else "Upload" if keep_checkout else "Check In",
            )
            for m, description, target, material, _ in dialog.rows:
                saved = remembered.get(m["grouping"]["representative_occurrence_id"])
                if saved and saved["member"]["member_id"] == m["member_id"]:
                    description.setText(saved["description"])
                    if not m.get("material_changed") and not (
                        (m.get("requires_target_choice") or len(m.get("matching_targets", [])) > 1)
                        and not saved["member"].get("matching_targets")
                    ):
                        index = target.findData(saved["target"])
                        if index >= 0:
                            target.setCurrentIndex(index)
            try:
                accepted = c.execute_dialog(dialog)
                if not accepted:
                    return None
                choices = dialog.choices()
                for choice in choices:
                    remembered[choice["member"]["grouping"]["representative_occurrence_id"]] = (
                        choice
                    )
                if dialog.separate_members:
                    for group in dialog.separate_members:
                        proposals.keep_separate(group)
                    force_review = True
                    continue
            finally:
                dialog.deleteLater()
        changed = False
        material_choices = {}
        for choice in choices:
            group = choice["member"]
            if choice["target"] == "choose_match":
                raise ws.WorkspaceError("Choose the matching published P-item or Keep separate")
            if choice["target"].startswith("join:"):
                proposals.targets[group["atoms"][0]["occurrence_id"]] = choice["target"].split(
                    ":", 1
                )[1]
                changed = True
            elif choice["target"] == "new" and group.get("matching_targets"):
                proposals.keep_separate(group)
                changed = True
            material = group["resolved_material"]
            if choice["material"] == "select" and choice["target"] != "reuse":
                bulk = choice.get("material_group")
                selected = material_choices.get(bulk) if bulk is not None else None
                if selected is None:
                    selected = yield from choose_revision(c, client, "M", "Frame member material")
                if selected is None:
                    return None
                if bulk is not None:
                    material_choices[bulk] = selected
                description = yield Request(
                    "Freezing grouping material properties…",
                    client.get_description,
                    (selected["id"],),
                )
                material = dict(
                    material_revision_id=selected["id"],
                    physical_material=description.get("physical_material"),
                )
            elif choice["material"] == "none" and choice["target"] != "reuse":
                material = dict(material_revision_id=None, physical_material=None)
            for atom in group["atoms"]:
                oid = atom["occurrence_id"]
                if proposals.materials[oid] != material:
                    proposals.materials[oid] = material
                    changed = True
        if changed:
            refreshed, unresolved = proposals.build()

            def structure(values):
                return [
                    (
                        g["member_id"],
                        [o["occurrence_id"] for o in g["occurrences"]],
                        g["published_equivalent"],
                        [m["member_id"] for m in g.get("matching_targets", [])],
                    )
                    for g in values
                ]

            if unresolved or structure(refreshed) != structure(groups):
                force_review = True
                continue
            by_mid = {g["member_id"]: g for g in refreshed}
            for choice in choices:
                group = by_mid[choice["member"]["member_id"]]
                group["resolved_material"] = proposals._material(group["atoms"][0])
                old = previous.get(group["member_id"])
                group["material_changed"] = bool(
                    old and group["resolved_material"] != proposals._old_material(old)
                )
                choice["member"] = group
                choice["material"] = (
                    "resolved" if group["resolved_material"]["material_revision_id"] else "none"
                )
            groups = refreshed
        for group in groups:
            for occurrence in group["occurrences"]:
                identities[occurrence["object_name"]]["member_id"] = group["member_id"]
        return choices, proposals


def workflow(
    c,
    document,
    *,
    keep_checkout,
    force_review=False,
    graph_checkout=None,
    recompute_dependencies=False,
):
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
        return result
    if not meta.ItemNumber.startswith("A"):
        raise ws.WorkspaceError("A FrameForge master must be a managed A-item")
    if not capability.get("rigid_member_grouping"):
        raise ws.WorkspaceError("Update the ForgePDM backend for version-3 frame member grouping")
    from . import editing

    document = yield from editing.ensure(c, client, document)
    if document is None:
        return
    meta = c._require_metadata(document)
    name, rid, path = document.Name, meta.RevisionId, document.FileName
    yield from c._editable(client, meta)
    checkout = yield from c._authorize_tree_labels(
        client, document, **({"allow_staging": True} if graph_checkout else {})
    )
    if graph_checkout and any(checkout[k] != graph_checkout[k] for k in ("id", "version")):
        raise ws.WorkspaceError("Frame checkout changed after assembly review")
    if recompute_dependencies:
        from . import assembly_operations

        yield from assembly_operations.recompute_for_publication(client, document)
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
    previous = {m["member_id"]: m for m in old["members"]} if old else {}
    states = yield Request(
        "Checking frame member states…",
        client.frame_preflight,
        (rid, [m["target_revision_id"] for m in previous.values()]),
    )
    removed = [m for mid, m in previous.items() if mid not in members]
    reviewed = yield from _grouped_choices(
        c,
        client,
        document,
        report,
        identities,
        previous,
        states,
        actor,
        force_review=force_review,
        keep_checkout=keep_checkout,
        removed=removed,
    )
    if reviewed is None:
        return None
    choices, proposals = reviewed
    selected = []
    for choice in choices:
        member = choice["member"]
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
                from . import frame_geometry

                binding = ws.binding(document.FileName, client.base_url, require_uploaded=False)
                selected_path = (
                    binding["root"]
                    / ".forgepdm/frame-comparisons"
                    / (reuse_data["target_file_id"] + ".FCStd")
                )
                yield Request(
                    "Verifying selected published geometry…",
                    client.download_file,
                    (
                        reuse_data["target_file_id"],
                        str(selected_path),
                        reuse_data["content_hash"],
                        reuse_data["byte_size"],
                    ),
                )
                shape = frame_geometry.snapshot_shape(selected_path)
                if member["resolved_material"] != proposals._old_material(reuse_data):
                    raise ws.WorkspaceError(
                        "Selected member has different material evidence; reconcile the material choice first"
                    )
                member["reference_row"], member["reference_shape"] = (
                    reuse_data["fabrication"],
                    shape,
                )
                proposals._occurrences(member)
                member["grouping"]["mode"] = "manual"
                proposals.paths[member["member_id"]] = selected_path
        if reuse_data is None:
            # A new/updated dataset is staged from the deterministic current
            # representative, even when its group previously reused a snapshot.
            atom = min(member["atoms"], key=lambda a: a["occurrence_id"])
            member["row"] = member["reference_row"] = atom["row"]
            member["reference_shape"] = proposals.shapes[atom["row"]["feature_name"]]
            proposals._occurrences(member)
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
            keep_material_snapshot=choice["material"] in ("keep", "resolved")
            and choice["target"] in ("mapped", "next")
            and not member.get("material_changed"),
            expected_checkout_id=None,
            expected_checkout_version=None,
            expected_description_token=None,
            acquire_checkout=False,
            expected_native_dataset_id=None,
            volume_mm3=member["reference_row"]["finished_volume_mm3"],
            fabrication=member["reference_row"],
            grouping=member["grouping"],
            physical_material=member["resolved_material"]["physical_material"],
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
        elif choice["material"] == "resolved":
            data["material_revision_id"] = member["resolved_material"]["material_revision_id"]
        if data["material_revision_id"]:
            material = yield Request(
                "Freezing selected material description…",
                client.get_description,
                (data["material_revision_id"],),
            )
            data["material_token"] = material["token"]
        selected.append(data)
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
    checkout = yield from c._authorize_tree_labels(
        client, document, **({"allow_staging": True} if graph_checkout else {})
    )
    if graph_checkout and any(checkout[k] != graph_checkout[k] for k in ("id", "version")):
        raise ws.WorkspaceError("Frame checkout changed after assembly review")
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
        if "PDMFrameGrouping" not in meta.PropertiesList:
            meta.addProperty("App::PropertyString", "PDMFrameGrouping", "ForgePDM")
        meta.PDMFrameGrouping = proposals.serialize_decisions()
        document.commitTransaction()
    except BaseException:
        document.abortTransaction()
        raise
    if not (yield from c._associate_fasteners(client, document)):
        return None
    yield from c._prepare_description(client, document, meta)
    from . import automatic_bom

    c.tree_labels.refresh(document)
    automatic_bom.assign_array_ids(document)
    yield from c._refresh_automatic_balloons(
        document, **({"allow_staging": True} if graph_checkout else {})
    )
    with cad.active_recompute_document(document):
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
        row = current_rows[
            next(
                o["object_name"]
                for o in member["occurrences"]
                if o["occurrence_id"] == member["grouping"]["representative_occurrence_id"]
            )
        ]
        if member["reuse"]:
            source = proposals.paths.get(member["member_id"])
            if source is None:
                raise ws.WorkspaceError(
                    "Reused member must belong to the frame's exact published mappings"
                )
            target_path = directory / "members" / (member["member_id"] + ".FCStd")
            shutil.copyfile(source, target_path)
            member.update(
                content_hash=ws.digest(target_path)[0], byte_size=ws.digest(target_path)[1]
            )
            continue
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
    bom_candidate = yield from automatic_bom.prepare(client, document, selected)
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
    if not capability.get("guarded_native_publication"):
        raise ws.WorkspaceError("Update/restart the backend for guarded native publication")
    intent = dict(
        expected_baseline=editing.baseline(binding["entry"]),
        format=3,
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
    if bom_candidate is not None:
        intent["automatic_bom"] = automatic_bom.for_snapshot(bom_candidate, source_hash)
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
    c.information(
        "ForgePDM",
        "Frame and {} fabricated member part(s) published. ".format(len(selected))
        + (
            automatic_bom.message(result["frame"].get("automatic_bom"))
            or "Review engineering BOM synchronization separately."
        ),
    )
    return result
