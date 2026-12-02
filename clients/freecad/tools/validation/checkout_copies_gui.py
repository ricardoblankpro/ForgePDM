"""Native checkout-copy regression; run only in an empty isolated FreeCAD.

Uses real CAD/workspace files and an in-memory checkout transport, with no HTTP.
The temporary profile must provide FrameForge 0.2.1. Call run(App, Gui, CASE_DIR).
"""


def run(App, Gui, directory):
    from datetime import datetime, timedelta, timezone
    import json
    import os
    from pathlib import Path
    from types import SimpleNamespace
    from uuid import uuid4

    import Part
    from PySide import QtWidgets
    from freecad.frameforge import profile
    from freecad.forgepdm import cad, checkout_cancel, commands, frameforge, tree_status, workspace
    from freecad.forgepdm.session import Session

    case = Path(directory).resolve()
    assert case.name.startswith("forgepdm-checkout-")
    assert Path(os.environ["FREECAD_USER_HOME"]).resolve().is_relative_to(case)
    assert Path(App.getUserAppDataDir()).resolve().is_relative_to(case)
    assert Path(App.ConfigGet("UserParameter")).resolve().is_relative_to(case)
    assert not App.listDocuments() and Session.client is None
    assert Path(commands.__file__).resolve().is_relative_to(Path(__file__).resolve().parents[2])
    checks = []
    server, actor, revision, item = (
        "http://checkout-fixture.invalid",
        str(uuid4()),
        str(uuid4()),
        str(uuid4()),
    )
    root = case / "workspace"
    with workspace.locked(root, server):
        config = root / "configurations" / uuid4().hex
        config.mkdir(parents=True)
    doc = App.newDocument("Snapshot")
    solid = doc.addObject("Part::Feature", "Solid")
    solid.Shape = Part.makeBox(10, 20, 30)
    commands._set_metadata(
        doc,
        ItemId=item,
        RevisionId=revision,
        ItemNumber="A999991",
        RevisionLabel="A",
        ServerUrl=server,
    )
    doc.Label = "A999991-A"
    doc.recompute()
    doc.saveAs(str(config / "source.FCStd"))
    Gui.getDocument(doc.Name).Modified = False
    entry = dict(
        path="source.FCStd",
        item_id=item,
        revision_id=revision,
        item_number="A999991",
        revision_label="A",
        dataset_id=str(uuid4()),
        file_id=str(uuid4()),
        working_hash=workspace.digest(doc.FileName)[0],
    )
    workspace._atomic_json(
        config / workspace.MANIFEST,
        dict(format=1, id=config.name, server_url=server, state="complete", documents=[entry]),
    )
    working = App.openDocument(workspace.fork_working(server, doc.FileName, []))
    working.Label = doc.Label
    working.Solid.Label = "Unsaved engineering edit"
    before = workspace.digest(working.FileName)
    undo = working.UndoCount
    lease = dict(
        revision_id=revision,
        user_id=actor,
        expires_at=(datetime.now(timezone.utc) + timedelta(hours=1)).isoformat(),
    )
    acquired = []
    client = SimpleNamespace(
        base_url=server,
        token="fixture",
        is_expired=lambda: False,
        acquire_checkout=lambda rev: acquired.append(rev) or lease,
        get_revision=lambda rev: dict(item_id=item),
    )
    Session.client, Session.user = client, dict(id=actor)

    def drive(workflow):
        value = None
        while True:
            try:
                request = workflow.send(value)
            except StopIteration:
                return
            value = request.function(*request.args, **request.kwargs)

    App.setActiveDocument(doc.Name)
    drive(commands.CheckoutCommand().action())
    assert App.ActiveDocument is working and acquired == [revision]
    assert len(App.listDocuments()) == 2
    assert cad.document_modified(working) and working.Solid.Label == "Unsaved engineering edit"
    assert workspace.digest(working.FileName) == before and working.UndoCount == undo
    checks.append(
        "checkout reuses exact open working copy and preserves unsaved edits, saved bytes and undo"
    )
    QtWidgets.QApplication.processEvents()
    for tree in Gui.getMainWindow().findChildren(QtWidgets.QTreeWidget):
        if tree.metaObject().className() != "Gui::TreeWidget":
            continue
        rows = [
            tree.topLevelItem(i)
            for i in range(tree.topLevelItemCount())
            if tree.topLevelItem(i).type() == 1000
        ]
        resolved = tree_status.documents_for_items(
            rows, list(App.listDocuments().values()), working
        )
        assert len(resolved) == 2 and {d.Name for d in resolved.values()} == {
            doc.Name,
            working.Name,
        }
        checks.append("native duplicate-label tree roots resolve separately")
    App.setActiveDocument(doc.Name)
    workflow = commands.CancelCheckoutCommand().action()
    request = next(workflow)
    request = workflow.send(request.function(*request.args))
    assert request.function is checkout_cancel.prepare and request.args[1] == working.FileName
    workflow.close()
    assert workspace.digest(working.FileName) == before and cad.document_modified(working)
    checks.append("cancel from snapshot reaches working-copy review without release or save")
    # Real FrameForge feature with deliberately older fabrication evidence.
    frame = App.newDocument("StaleFrame")
    beam = frame.addObject("Part::FeaturePython", "Beam")
    beam.addExtension("Part::AttachExtensionPython")
    profile.Profile(
        beam,
        40,
        40,
        2,
        2,
        0,
        0,
        500,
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
    frame.recompute()
    commands._set_metadata(
        frame,
        ItemId=str(uuid4()),
        RevisionId=str(uuid4()),
        ItemNumber="A999992",
        RevisionLabel="A",
        ServerUrl=server,
    )
    path = workspace.prepare_working(server, root)
    frame.saveAs(path)
    report = frameforge.inspect(frame)
    ids = frameforge.identity_plan(frame, report)
    frameforge.apply_identities(frame, ids)
    original = dict(report["members"][0], finished_length_mm=499)
    frameforge.restore_manifest(
        frame,
        dict(
            format=1,
            adapter=frameforge.VERSION,
            revision_id=commands._metadata(frame).RevisionId,
            members=[
                dict(
                    member_id=ids[beam.Name]["member_id"],
                    target_revision_id=str(uuid4()),
                    target_dataset_id=str(uuid4()),
                    target_file_id=str(uuid4()),
                    description="Fixture beam",
                    fabrication=original,
                    occurrences=[
                        dict(object_name=beam.Name, occurrence_id=ids[beam.Name]["occurrence_id"])
                    ],
                )
            ],
        ),
    )
    try:
        cad.capture_bom(frame)
    except workspace.WorkspaceError as error:
        assert "geometry changed" in str(error)
    else:
        raise AssertionError("Strict BOM synchronization accepted stale member evidence")
    current_revision = commands._metadata(frame).RevisionId
    lease["revision_id"] = current_revision
    drive(commands.OpenForEditingCommand().action())
    assert App.ActiveDocument is frame and cad.document_modified(frame)
    checks.append(
        "Open for Editing accepts stale FrameForge evidence while strict BOM capture still rejects it"
    )
    Session.client, Session.user = None, None
    result = dict(
        freecad=App.Version()[:3],
        checks=checks,
        transport="in-memory; no HTTP or production mutations",
    )
    (case / "result.json").write_text(json.dumps(result, indent=2))
    for document in list(App.listDocuments().values()):
        Gui.getDocument(document.Name).Modified = False
        App.closeDocument(document.Name)
    return result
