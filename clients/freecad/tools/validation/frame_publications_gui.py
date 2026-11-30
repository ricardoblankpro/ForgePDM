"""Native FrameForge acceptance in a separate empty process/profile.

Call run(App, Gui, CASE_DIR). Publication case requires connection.json from a
fresh disposable server (editor credentials and project_id); never use production.
The harness changes fixture CAD/HTTP records and GUI callbacks, then closes its
fixture documents. Its caller owns process shutdown and error reporting.
"""


def run(App, Gui, directory):
    from pathlib import Path
    import json
    import os
    import time
    from PySide import QtWidgets

    case = Path(directory).resolve()
    assert case.name.startswith("forgepdm-frame-")
    assert Path(os.environ["FREECAD_USER_HOME"]).resolve().is_relative_to(case)
    assert not App.listDocuments(), "Use an empty isolated FreeCAD process"
    from freecad.forgepdm.session import Session

    assert Session.client is None, "Use a signed-out isolated profile"
    from urllib.parse import urlparse

    connection = json.loads((case / "connection.json").read_text())
    url = urlparse(connection["url"])
    assert url.hostname in ("127.0.0.1", "localhost") and url.port not in (None, 8000)
    from concurrent.futures import ThreadPoolExecutor
    from freecad.frameforge import profile
    from freecad.forgepdm import (
        api,
        commands as c,
        cad,
        workspace as ws,
        frameforge as ff,
        frame_workflow,
    )
    from freecad.forgepdm.frameforge_ui import FrameForgeMapping
    from freecad.forgepdm.jobs import WorkflowJob, Request
    from freecad.forgepdm.session import Session

    connection = json.loads((case / "connection.json").read_text())
    client = api.ForgePDMClient(connection["url"])
    executor = ThreadPoolExecutor(max_workers=1)

    def worker(fn, *args, **kw):
        return executor.submit(fn, *args, **kw).result(timeout=20)

    user = worker(client.login, connection["username"], connection["password"])
    Session.set_client(client, user)
    material = worker(
        client.create_item,
        "part",
        "C15 stock",
        None,
        number_series="M",
        physical_material=dict(
            version=1,
            source_uuid="06ae5c92-de7b-46c9-984d-4dd87964bc5c",
            name="Steel C15",
            density_kg_m3="7800",
        ),
    )
    item = worker(client.create_item, "assembly", "Frame fixture", connection["project_id"])
    path = worker(client.prepare_working, str(case / "workspace"))
    doc = App.newDocument("FrameMaster")
    frame_group = doc.addObject("Assembly::AssemblyObject", "Assembly")
    c._set_metadata(
        doc,
        ItemId=item["id"],
        RevisionId=item["current_revision_id"],
        ItemNumber=item["number"],
        RevisionLabel="A",
        ServerUrl=client.base_url,
    )
    for i, length in enumerate([500, 700]):
        obj = doc.addObject("Part::FeaturePython", "Beam" + str(i))
        frame_group.addObject(obj)
        obj.addExtension("Part::AttachExtensionPython")
        profile.Profile(
            obj,
            40,
            40,
            2,
            2,
            0,
            0,
            length,
            2.4,
            0,
            False,
            0,
            0,
            "Steel",
            "Square Hollow",
            "40x40x2",
            False,
        )
        obj.Placement.Base = App.Vector(0, i * 100, 0)
    doc.recompute()
    doc.saveAs(path)
    repeat = doc.addObject("App::Link", "Repeat")
    repeat.setLink(doc.getObject("Beam0"))
    frame_group.addObject(repeat)
    repeat.Placement.Base = App.Vector(100, 0, 0)
    doc.recompute()
    doc.save()
    if doc.HasPendingTransaction:
        doc.commitTransaction()
    Gui.getDocument(doc.Name).Modified = False
    original_dialog = c.execute_dialog

    def accept_dialog(dialog):
        if isinstance(dialog, FrameForgeMapping):
            for m, description, target, mat, old in dialog.rows:
                if old is None:
                    mat.setCurrentIndex(mat.findData("select"))
            return True
        return original_dialog(dialog)

    c.execute_dialog = accept_dialog
    messages = []
    c.information = lambda *args: messages.append(args)

    def select_record(title, prompt, fetch, label, args=(), kwargs=None, allow_projectless=False):
        assert title != "Projects", "Registered frame publication must never ask for a project"
        page = yield Request("Fixture selection", fetch, args, kwargs or {})
        ids = (
            {connection["project_id"]}
            if title == "Projects"
            else {material["id"], material["current_revision_id"]}
        )
        return next(row for row in page["items"] if row["id"] in ids)

    c._select_record = select_record

    def drive(workflow):
        job = WorkflowJob(workflow)
        job.start()
        deadline = time.monotonic() + 60
        while not job.done and time.monotonic() < deadline:
            job.poll()
            QtWidgets.QApplication.processEvents()
            time.sleep(0.005)
        assert job.done, "Native frame workflow timeout"
        if job.error:
            raise job.error

    # Simulate a committed POST whose response never reached the client.
    original_publish = client.publish_frame

    def lost_response(*args, **kwargs):
        original_publish(*args, **kwargs)
        raise TimeoutError("Fixture dropped the committed publication response")

    client.publish_frame = lost_response
    try:
        drive(frame_workflow.workflow(c, doc, keep_checkout=True))
    except TimeoutError:
        pass
    else:
        raise AssertionError("Lost-response fixture did not interrupt transfer")
    client.publish_frame = original_publish
    drive(frame_workflow.workflow(c, doc, keep_checkout=True))
    manifest = ff.manifest(doc)
    assert len(manifest["members"]) == 2, manifest
    assert sum(len(m["occurrences"]) for m in manifest["members"]) == 3
    assert not cad.document_modified(doc)
    from freecad.forgepdm import tree_status

    QtWidgets.QApplication.processEvents()
    before_tree = (
        ws.digest(doc.FileName)[0],
        cad.document_modified(doc),
        {o.Name: (o.Label, str(getattr(o, "PID", ""))) for o in doc.Objects},
    )
    display = tree_status.Controller()
    display.timer.stop()
    captures, _ = tree_status.collect(client)
    tree_snapshot = worker(client.fetch_tree_status, list(captures.values()), {})
    display.column.render(client, tree_snapshot)
    seen = set()
    expected = {o["object_name"]: m for m in manifest["members"] for o in m["occurrences"]}
    for tree in Gui.getMainWindow().findChildren(QtWidgets.QTreeWidget):
        if tree.metaObject().className() != "Gui::TreeWidget":
            continue
        iterator = QtWidgets.QTreeWidgetItemIterator(tree)
        while iterator.value():
            node = iterator.value()
            member = expected.get(node.text(2))
            if member:
                assert node.text(0).startswith(
                    member["item_number"] + "-" + member["revision_label"] + "|"
                ), node.text(0)
                assert node.text(4) == member["description"], node.text(4)
                seen.add(node.text(2))
            iterator += 1
    assert seen == set(expected), seen
    display.close()
    assert before_tree == (
        ws.digest(doc.FileName)[0],
        cad.document_modified(doc),
        {o.Name: (o.Label, str(getattr(o, "PID", ""))) for o in doc.Objects},
    )
    refs = cad.capture_bom(doc)
    assert len(refs) == 3
    prepared = worker(client.prepare_cad_bom, path, item["current_revision_id"], refs)
    assert len(prepared["references"]) == 3
    from freecad.forgepdm.bom import propose_lines

    proposal = propose_lines(
        dict(profile="freecad-app-link-v1", references=prepared["references"]),
        [(r["object_name"], r["property_name"]) for r in prepared["references"]],
    )
    bom = worker(client.bom_snapshot, item["current_revision_id"])
    worker(
        client.synchronize_cad_bom,
        path,
        item["current_revision_id"],
        refs,
        prepared["source_hash"],
        [line.as_payload() for line in proposal],
        bom,
    )
    assert sorted(line.quantity for line in proposal) == [1, 2]
    from freecad.forgepdm import (
        drawing_bom,
        drawing_balloons,
        balloon_geometry,
        balloon_auto,
        insertion,
        tree_status,
    )

    shared = worker(client.bom_report, item["current_revision_id"])
    assert shared["mass"]["mass_kg"] is not None, shared["mass"]
    assert all(m["mass_kg"] is not None for m in manifest["members"])
    first_manifest = manifest
    page = doc.addObject("TechDraw::DrawPage", "Page")
    template = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    template_path = case / "template.svg"
    template_path.write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" width="297mm" height="210mm" viewBox="0 0 297 210"/>'
    )
    template.Template = str(template_path)
    page.Template = template
    view = doc.addObject("TechDraw::DrawViewPart", "View")
    view.Source = [doc.getObject("Beam0"), doc.getObject("Beam1"), repeat]
    view.Direction = (0, 0, 1)
    view.X, view.Y = 148.5, 145
    view.ScaleType = "Custom"
    view.Scale = 0.6
    page.addView(view)
    direct = {
        **{k: v for k, v in shared.items() if k != "views"},
        "view": "direct",
        "lines": shared["views"]["direct"],
    }
    table = drawing_bom.apply(doc, page, None, direct, drawing_bom.DEFAULT, {}, 148.5, 40)
    own = doc.addObject("TechDraw::DrawViewBalloon", "PIDBalloon")
    own.addProperty("App::PropertyString", "TargetName", "FrameForge")
    own.TargetName = "Beam0"
    own.Text = "FF-keep"
    own.SourceView = view
    page.addView(own)
    doc.recompute()
    cad.settle_techdraw(doc)
    assert list(balloon_auto.workflow(own)) == [] and own.Text == "FF-keep"
    first_member = ff.occurrence(doc, doc.getObject("Beam0"))
    assert balloon_geometry.revision(doc.getObject("Beam0")) == first_member["target_revision_id"]
    line = next(
        line
        for line in direct["lines"]
        if line["component_revision_id"] == first_member["target_revision_id"]
    )
    drawing_balloons.bind(doc, page, own, table, drawing_bom.row_key(line), convert_frameforge=True)
    assert not hasattr(own, "TargetName") and own.PDMBOMPosition == str(line["position"])
    meta = doc.getObject("ForgePDM_Metadata")
    meta.addProperty("App::PropertyBool", "AutomaticDrawingPDFs", "ForgePDM")
    meta.AutomaticDrawingPDFs = True
    drive(frame_workflow.workflow(c, doc, keep_checkout=True))
    publications = worker(client.list_drawings, item["current_revision_id"])
    assert publications, publications
    manifest = ff.manifest(doc)
    # Historical retrieval reconstructs the exact frame and its member mapping.
    configuration = worker(
        client.retrieve_configuration,
        str(case / "retrieval"),
        item["current_revision_id"],
        first_manifest["source_dataset_id"],
        first_manifest["source_file_id"],
    )
    opened = cad.open_configuration(configuration, c._set_metadata)
    olddoc = opened["root"]
    assert ff.manifest(olddoc)["source_dataset_id"] == first_manifest["source_dataset_id"]
    worker(ws.finish, client, configuration)
    target = App.newDocument("Destination")
    target.saveAs(str(case / "destination.FCStd"))
    target.addObject("Assembly::AssemblyObject", "Assembly")
    c._set_metadata(
        target,
        ItemId="fixture-destination",
        RevisionId="fixture-destination-A",
        ItemNumber="A-FIXTURE",
        RevisionLabel="A",
        ServerUrl=client.base_url,
    )
    occurrence = insertion.insert(target, olddoc, "Frame representation")
    group = insertion.representation(occurrence)
    assert len(group.Group) == 3
    assert insertion.source(occurrence).Document is olddoc
    occurrence.Placement = App.Placement(App.Vector(150, 50, 30), App.Rotation())
    original_occurrence_pose = list(occurrence.Placement.toMatrix().A)
    original_links = [link.Name for link in group.Group]
    App.setActiveDocument(doc.Name)
    controller = tree_status.Controller()
    controller.timer.stop()
    captures, _ = tree_status.collect(client)
    snapshot = worker(client.fetch_tree_status, list(captures.values()), {})
    for m in ff.manifest(doc)["members"]:
        assert m["target_revision_id"] in snapshot["remote"]
    controller.column.render(client, snapshot)
    controller.close()

    old_pins = {m["member_id"]: m["target_revision_id"] for m in manifest["members"]}
    doc.getObject("Beam0").ProfileLength = 600
    doc.recompute()
    drive(frame_workflow.workflow(c, doc, keep_checkout=False))
    manifest = ff.manifest(doc)
    assert old_pins == {m["member_id"]: m["target_revision_id"] for m in manifest["members"]}
    assert worker(client.get_checkout, item["current_revision_id"]) is None
    assert not cad.document_modified(doc)
    for m in manifest["members"]:
        assert worker(client.get_checkout, m["target_revision_id"]) is None
    latest = worker(
        client.retrieve_configuration,
        str(case / "latest"),
        item["current_revision_id"],
        manifest["source_dataset_id"],
        manifest["source_file_id"],
    )
    latest_opened = cad.open_configuration(latest, c._set_metadata)
    worker(ws.finish, client, latest)
    insertion.retarget(group, latest_opened["root"])
    assert insertion.source(occurrence).Document is latest_opened["root"]
    assert list(occurrence.Placement.toMatrix().A) == original_occurrence_pose
    assert [link.Name for link in group.Group] == original_links
    assert olddoc.getObject("Beam0").ProfileLength == 500
    assert latest_opened["root"].getObject("Beam0").ProfileLength == 600
    App.closeDocument(target.Name)
    for bundle_opened in (latest_opened, opened):
        for opened_doc in reversed(bundle_opened["owned"]):
            App.closeDocument(opened_doc.Name)
    App.setActiveDocument(doc.Name)
    report = {
        "checks": [
            "Committed HTTP publication recovers a lost response without duplicate parts",
            "Assigned-material finished mass in shared BOM",
            "FrameForge PID ownership preserved until explicit conversion",
            "Converted balloon uses EBOM Position",
            "Automatic exact-source drawing PDF publication",
            "Historical frame retrieval restores member manifest",
            "Complete rigid frame insertion includes repeated member",
            "Rigid snapshot retarget preserves occurrence/member links and historical geometry",
            "Native tree status fetch includes managed member revisions",
            "Atomic native/HTTP frame and member publication",
            "Initial and repeated frame publications never ask for project reassignment",
            "Members inside native Assembly display P numbers and descriptions without source mutation",
            "Stable P identities after profile-length edit",
            "Repeated native link yields quantity two",
            "Explicit member-manifest EBOM synchronization",
            "Check In releases all changed member and master leases",
            "Source remains clean after publication",
        ],
        "members": len(manifest["members"]),
        "messages": messages,
    }
    (case / "report.json").write_text(json.dumps(report, indent=2))
    (case / "failure.txt").unlink(missing_ok=True)
    App.closeDocument(doc.Name)
    Session.clear()
    executor.shutdown()
