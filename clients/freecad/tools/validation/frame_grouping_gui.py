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
        frameforge as ff,
        frame_workflow,
        cad,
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
    frame_group.Placement = App.Placement(
        App.Vector(130, -50, 200), App.Rotation(App.Vector(2, 1, 3), 29)
    )
    c._set_metadata(
        doc,
        ItemId=item["id"],
        RevisionId=item["current_revision_id"],
        ItemNumber=item["number"],
        RevisionLabel="A",
        ServerUrl=client.base_url,
    )
    for i, length in enumerate([500, 500, 700]):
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
                if old is None and mat.findData("resolved") < 0:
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

    review_count = [0]

    def count_review(dialog):
        review_count[0] += 1
        return accept_dialog(dialog)

    before_cancel = (doc.FileName, ff.inspect(doc))
    c.execute_dialog = lambda dialog: False
    drive(frame_workflow.workflow(c, doc, keep_checkout=True))
    assert before_cancel == (doc.FileName, ff.inspect(doc))
    assert all(
        ff.identity(doc.getObject(r["object_name"])) is None for r in ff.inspect(doc)["members"]
    )
    assert not worker(client.list_datasets, item["current_revision_id"])
    c.execute_dialog = count_review
    publish = client.publish_frame

    def lose_response(*args, **kwargs):
        publish(*args, **kwargs)
        raise TimeoutError("Disposable lost-response fixture")

    client.publish_frame = lose_response
    try:
        drive(frame_workflow.workflow(c, doc, keep_checkout=True))
    except TimeoutError:
        pass
    else:
        raise AssertionError("Expected lost-response interruption")
    client.publish_frame = publish
    drive(frame_workflow.workflow(c, doc, keep_checkout=True))
    assert review_count[0] == 1
    original = ff.manifest(doc)
    assert original["format"] == 2
    assert sorted(len(m["occurrences"]) for m in original["members"]) == [1, 3]
    grouped = next(m for m in original["members"] if len(m["occurrences"]) == 3)
    assert grouped["mass_kg"] and grouped["physical_material"]
    assert len(cad.capture_bom(doc)) == 4
    from freecad.forgepdm import insertion, frame_geometry

    destination = App.newDocument("GroupedInsertionQA")
    destination.saveAs(str(case / "grouped-insertion.FCStd"))
    rigid = insertion.build(destination, doc, "Grouped frame")
    destination.recompute()
    current_rows = {r["object_name"]: r for r in ff.inspect(doc)["members"]}
    for source_member, inserted in zip(insertion.source_members(doc), rigid.Group):
        row = current_rows[source_member.Name]
        assert frame_geometry.verify(
            frame_geometry.local_shape(doc, row), inserted.Shape, row["placement"]
        ), source_member.Name
    App.closeDocument(destination.Name)
    App.setActiveDocument(doc.Name)
    from freecad.forgepdm.bom import propose_lines

    refs = cad.capture_bom(doc)
    prepared = worker(client.prepare_cad_bom, path, item["current_revision_id"], refs)
    proposal = propose_lines(
        dict(profile="freecad-app-link-v1", references=prepared["references"]),
        [(r["object_name"], r["property_name"]) for r in prepared["references"]],
    )
    assert sorted(line.quantity for line in proposal) == [1, 3]
    snapshot = worker(client.bom_snapshot, item["current_revision_id"])
    worker(
        client.synchronize_cad_bom,
        path,
        item["current_revision_id"],
        refs,
        prepared["source_hash"],
        [line.as_payload() for line in proposal],
        snapshot,
    )
    shared = worker(client.bom_report, item["current_revision_id"])
    assert shared["mass"]["mass_kg"] is not None
    frozen_bom = worker(client.get_bom, item["current_revision_id"])
    pins = {m["member_id"]: m["target_dataset_id"] for m in original["members"]}
    review_count[0] = 0
    drive(frame_workflow.workflow(c, doc, keep_checkout=True))
    assert review_count[0] == 0, "Unchanged Upload opened review"
    assert pins == {m["member_id"]: m["target_dataset_id"] for m in ff.manifest(doc)["members"]}

    def add_member(name, length):
        obj = doc.addObject("Part::FeaturePython", name)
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
        obj.Placement = App.Placement(
            App.Vector(300, 200, 100), App.Rotation(App.Vector(1, 2, 3), 37)
        )
        doc.recompute()
        return obj

    add_member("Added", 500)
    drive(frame_workflow.workflow(c, doc, keep_checkout=True))
    joined = ff.manifest(doc)
    assert len(joined["members"]) == 2
    assert (
        len(
            next(m for m in joined["members"] if m["member_id"] == grouped["member_id"])[
                "occurrences"
            ]
        )
        == 4
    )
    assert {m["member_id"]: m["target_dataset_id"] for m in joined["members"]} == pins
    review_count[0] = 0
    doc.getObject("Beam0").ProfileLength = 600
    doc.recompute()
    drive(frame_workflow.workflow(c, doc, keep_checkout=True))
    assert review_count[0] == 1
    changed = ff.manifest(doc)
    changed_pins = {m["member_id"]: m["target_dataset_id"] for m in changed["members"]}
    assert len(changed["members"]) == 3
    assert pins[grouped["member_id"]] == changed_pins[grouped["member_id"]]
    assert (
        len(
            next(m for m in changed["members"] if m["member_id"] == grouped["member_id"])[
                "occurrences"
            ]
        )
        == 2
    )
    assert len(cad.capture_bom(doc)) == 5
    separate_once = [False]

    def separate_review(dialog):
        if isinstance(dialog, FrameForgeMapping) and not separate_once[0]:
            group = next(m for m, *_ in dialog.rows if m["member_id"] == grouped["member_id"])
            dialog.separate_members = [group]
            separate_once[0] = True
            return 2
        return accept_dialog(dialog)

    c.execute_dialog = separate_review
    drive(frame_workflow.workflow(c, doc, keep_checkout=True, force_review=True))
    separated = ff.manifest(doc)
    assert len(separated["members"]) == 4
    assert doc.getObject("ForgePDM_Metadata").PDMFrameGrouping
    separated_pins = {m["member_id"]: m["target_dataset_id"] for m in separated["members"]}
    drive(frame_workflow.workflow(c, doc, keep_checkout=True))
    assert separated_pins == {
        m["member_id"]: m["target_dataset_id"] for m in ff.manifest(doc)["members"]
    }
    # A new matching member now has TWO established P-items to choose from.
    add_member("ChooseTarget", 500)
    matched = [False]

    def multiple_review(dialog):
        if isinstance(dialog, FrameForgeMapping):
            for m, description, target, mat, old in dialog.rows:
                if len(m.get("matching_targets", [])) > 1:
                    options = m["matching_targets"]
                    target.setCurrentIndex(target.findData("join:" + options[-1]["member_id"]))
                    matched[0] = True
        return accept_dialog(dialog)

    c.execute_dialog = multiple_review
    drive(frame_workflow.workflow(c, doc, keep_checkout=True))
    assert matched[0] and len(ff.manifest(doc)["members"]) == 4
    changed = ff.manifest(doc)
    changed_pins = {m["member_id"]: m["target_dataset_id"] for m in changed["members"]}
    c.execute_dialog = count_review
    review_count[0] = 0
    drive(frame_workflow.workflow(c, doc, keep_checkout=False))
    assert review_count[0] == 0, "Unchanged Check In opened review"
    assert changed_pins == {
        m["member_id"]: m["target_dataset_id"] for m in ff.manifest(doc)["members"]
    }
    for member in changed["members"]:
        assert worker(client.get_checkout, member["target_revision_id"]) is None
    assert worker(client.get_checkout, item["current_revision_id"]) is None
    assert frozen_bom == worker(client.get_bom, item["current_revision_id"]), (
        "Publication silently changed EBOM"
    )
    # Strict BOM capture on historical retrieval uses each occurrence's evidence.
    configuration = worker(
        client.retrieve_configuration,
        str(case / "historical-grouped"),
        item["current_revision_id"],
        original["source_dataset_id"],
        original["source_file_id"],
    )
    historical = cad.open_configuration(configuration, c._set_metadata)
    assert len(cad.capture_bom(historical["root"])) == 4
    assert {
        m["member_id"]: m["target_dataset_id"] for m in ff.manifest(historical["root"])["members"]
    } == pins
    from freecad.forgepdm import workspace

    worker(workspace.finish, client, configuration)
    for historical_document in reversed(historical["owned"]):
        App.closeDocument(historical_document.Name)
    App.setActiveDocument(doc.Name)
    # New master revisions copy grouping decisions and exact member pins.
    for line in frozen_bom:
        worker(client.transition, line["component_revision_id"], "released")
    worker(client.transition, item["current_revision_id"], "released")
    c.ask_text = lambda *a, **kw: "Disposable grouped revision acceptance"
    c._choose_workspace = lambda *a: str(case / "next-revision-workspace")
    import os

    os.environ["XDG_STATE_HOME"] = str(case / "state")
    previous_names = set(App.listDocuments())
    drive(c.NewRevisionCommand().action())
    newdocs = [d for name, d in App.listDocuments().items() if name not in previous_names]
    assert len(newdocs) == 1
    nextdoc = newdocs[0]
    assert (
        nextdoc.getObject("ForgePDM_Metadata").PDMFrameGrouping
        == doc.getObject("ForgePDM_Metadata").PDMFrameGrouping
    )
    assert {
        m["member_id"]: m["target_dataset_id"] for m in ff.manifest(nextdoc)["members"]
    } == changed_pins
    App.closeDocument(nextdoc.Name)
    report = dict(
        checks=[
            "Initial mapping reviewed once; lost response recovered with frozen version-3 intent",
            "Cancellation leaves native identities and server datasets unchanged",
            "Unchanged Upload has no review or new member datasets",
            "New rotated member joins an identical mapped part after material resolution",
            "Keep separate persists through subsequent uploads",
            "Multiple existing matches require explicit target selection",
            "Automatic group splits; unchanged subset retains its original exact P-item pins",
            "Unchanged Check In has no review, preserves pins and releases retained leases",
            "Explicit EBOM captures grouped quantity three and physical mass; later publications leave it frozen",
            "New master revision preserves grouping decisions and exact P-item pins",
            "Historical grouped retrieval passes strict occurrence-specific BOM evidence checks",
            "Rigid insertion preserves global positions of grouped members and repeated links under a rotated translated frame container",
        ],
        addon=__import__("freecad.forgepdm", fromlist=["*"]).__version__,
    )
    (case / "native-grouping-report.json").write_text(json.dumps(report, indent=2))
    (case / "native-failure.txt").unlink(missing_ok=True)
    App.closeDocument(doc.Name)
    Session.clear()
    executor.shutdown()
