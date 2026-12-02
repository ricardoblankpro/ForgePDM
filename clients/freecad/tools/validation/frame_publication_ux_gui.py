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

    review_count = [0]

    def count_review(dialog):
        review_count[0] += 1
        return accept_dialog(dialog)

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
    pins = {m["member_id"]: m["target_dataset_id"] for m in original["members"]}
    review_count[0] = 0
    drive(frame_workflow.workflow(c, doc, keep_checkout=True))
    assert review_count[0] == 0, "Unchanged Upload opened review"
    assert pins == {m["member_id"]: m["target_dataset_id"] for m in ff.manifest(doc)["members"]}
    doc.getObject("Beam0").ProfileLength = 600
    doc.recompute()
    drive(frame_workflow.workflow(c, doc, keep_checkout=True))
    assert review_count[0] == 1
    changed = ff.manifest(doc)
    changed_pins = {m["member_id"]: m["target_dataset_id"] for m in changed["members"]}
    assert sum(pins[k] != changed_pins[k] for k in pins) == 1
    review_count[0] = 0
    drive(frame_workflow.workflow(c, doc, keep_checkout=False))
    assert review_count[0] == 0, "Unchanged Check In opened review"
    assert changed_pins == {
        m["member_id"]: m["target_dataset_id"] for m in ff.manifest(doc)["members"]
    }
    for member in changed["members"]:
        assert worker(client.get_checkout, member["target_revision_id"]) is None
    assert worker(client.get_checkout, item["current_revision_id"]) is None
    report = dict(
        checks=[
            "Initial mapping reviewed once; lost response recovered with frozen version-2 intent",
            "Unchanged Upload has no review or new member datasets",
            "Single modified member reviewed once and only that member republishes",
            "Unchanged Check In has no review, preserves pins and releases retained leases",
        ],
        addon=__import__("freecad.forgepdm", fromlist=["*"]).__version__,
    )
    (case / "native-ux-report.json").write_text(json.dumps(report, indent=2))
    (case / "native-failure.txt").unlink(missing_ok=True)
    App.closeDocument(doc.Name)
    Session.clear()
    executor.shutdown()
