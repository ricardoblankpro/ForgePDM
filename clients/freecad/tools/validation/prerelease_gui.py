"""Native portion of the disposable prerelease rehearsal."""

from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
from time import monotonic, sleep
from unittest.mock import patch


def startup(app, gui, case):
    import freecad.forgepdm as addon
    from freecad.forgepdm.session import Session
    from PySide import QtCore

    profile = case / "profile"
    assert Path(app.getUserAppDataDir()).resolve() == profile
    assert Path(addon.__file__).resolve().is_relative_to(profile / "Mod/ForgePDM")
    assert not app.listDocuments()
    assert "ForgePDMWorkbench" in gui.listWorkbenches()
    gui.activateWorkbench("ForgePDMWorkbench")
    assert gui.activeWorkbench().name() == "ForgePDMWorkbench"
    assert Session.client is None
    return {
        "freecad": ".".join(app.Version()[:3]),
        "qt": QtCore.qVersion(),
        "addon": addon.__version__,
    }


def revision_cycle(app, gui, case, url, password):
    """Execute registered command workflows with deterministic dialog responses."""
    from freecad.forgepdm import browser_panel, commands, settings, tasks, ui, workspace
    from freecad.forgepdm.jobs import Context
    from freecad.forgepdm.session import Session

    checks = []
    warnings = []
    snapshot_hash = None

    def choose(title, prompt, choices, default=None):
        if title == "New ForgePDM Item":
            return "part" if app.ActiveDocument.getObject("Box") else "assembly"
        if title == "Projects":
            return next(choice for choice in choices if choice.startswith("PRJ-QA —"))
        if title == "Manage Component":
            return "Adopt a newer revision of the same item"
        if title == "CAD Snapshots":
            assert snapshot_hash is not None
            return next(choice for choice in choices if choice.endswith(snapshot_hash[:8]))
        assert default in choices, (title, prompt, choices)
        return default

    with ThreadPoolExecutor(max_workers=1) as worker:

        def request(function, *args):
            return worker.submit(function, *args).result()

        def drive(workflow):
            context = Context()
            try:
                operation = next(workflow)
                while True:
                    try:
                        value = request(operation.execute, context)
                    except Exception as error:
                        # Pass failures into the real workflow for its normal cleanup.
                        operation = workflow.throw(error)
                    else:
                        operation = workflow.send(value)
            except StopIteration:
                return
            finally:
                workflow.close()

        def command(name):
            captured = []
            with patch.object(tasks, "run", captured.append):
                gui.runCommand("ForgePDM_" + name)
            assert len(captured) == 1, f"Registered command did not launch: {name}"
            drive(captured[0])

        def create_document(name, setup):
            document = app.newDocument(name)
            document.saveAs(str(case / f"{name}.FCStd"))
            setup(document)
            document.recompute()
            document.save()
            return document

        def publish_bom(document):
            app.setActiveDocument(document.Name)
            command("Upload")
            drive(commands._synchronize_bom(client, document.ForgePDM_Metadata.RevisionId))

        def check_in_and_release(document):
            app.setActiveDocument(document.Name)
            command("CheckIn")
            command("Release")
            revision = request(client.get_revision, document.ForgePDM_Metadata.RevisionId)
            assert revision["lifecycle_state"] == "released"
            assert request(client.get_checkout, revision["id"]) is None
            return revision

        def pin(document):
            entry = workspace.binding(document.FileName, url)["entry"]
            return entry["revision_id"], entry["dataset_id"], entry["file_id"]

        def verify_bom(assembly, component):
            lines = request(client.get_bom, assembly[0])
            assert [(line["component_revision_id"], line["quantity"]) for line in lines] == [
                (component[0], "1")
            ]
            manifest = request(client.get_manifest, assembly[1])
            assert manifest["source_file_id"] == assembly[2]
            assert [
                (ref["target_revision_id"], ref["target_dataset_id"], ref["target_file_id"])
                for ref in manifest["references"]
            ] == [component]

        def add_link(document):
            link = document.addObject("App::Link", "Component")
            link.setLink(part_a.Box)

        with (
            patch.object(ui, "login_form", return_value=(url, "rehearsal", password, 15)),
            patch.multiple(
                commands,
                ask_choice=choose,
                ask_text=lambda *_args: "Increase length from 10 to 25 mm",
                information=lambda *_args: None,
                warning=lambda _title, message: warnings.append(message),
                select_bom_occurrences=lambda rows: [
                    (row["object_name"], row["property_name"]) for row in rows
                ],
                review_bom=lambda *_args: True,
                select_replacement_occurrences=lambda rows, _selected: [
                    row["object_name"] for row in rows
                ],
                review_component_replacement=lambda *_args: True,
            ),
        ):
            command("Login")
            client = Session.require_client()
            assert client.base_url == url and Session.user["username"] == "rehearsal"
            settings.save_workspace(case / "workspace", url, Session.user["id"])
            checks.append("Registered Workbench login connected to the disposable wheel backend")

            part_a = create_document("SamplePart", lambda doc: doc.addObject("Part::Box", "Box"))
            command("Upload")
            check_in_and_release(part_a)
            part_a_pin = pin(part_a)
            assembly_a = create_document("SampleAssembly", add_link)
            publish_bom(assembly_a)
            original = check_in_and_release(assembly_a)
            assembly_a_pin = pin(assembly_a)
            verify_bom(assembly_a_pin, part_a_pin)
            assert abs(assembly_a.Component.Shape.Volume - 1000) < 1e-6
            checks.append("Published and released assembly A with one exact component A pin")

            app.setActiveDocument(part_a.Name)
            command("NewRevision")
            part_b = app.ActiveDocument
            assert part_b.ForgePDM_Metadata.RevisionLabel == "B"
            part_b.Box.Length = 25
            check_in_and_release(part_b)
            part_b_pin = pin(part_b)
            assert part_b_pin != part_a_pin

            app.setActiveDocument(assembly_a.Name)
            command("NewRevision")
            assembly_b = app.ActiveDocument
            assert assembly_b.ForgePDM_Metadata.RevisionLabel == "B"
            snapshot_hash = next(
                record["content_hash"]
                for dataset in request(client.list_datasets, part_b_pin[0])
                if dataset["id"] == part_b_pin[1]
                for record in dataset["files"]
                if record["id"] == part_b_pin[2]
            )
            gui.Selection.clearSelection()
            gui.Selection.addSelection(assembly_b.Component)
            command("ManageComponent")
            publish_bom(assembly_b)
            check_in_and_release(assembly_b)
            assembly_b_pin = pin(assembly_b)
            assert assembly_b_pin != assembly_a_pin
            verify_bom(assembly_b_pin, part_b_pin)
            assert abs(assembly_b.Component.Shape.Volume - 2500) < 1e-6
            checks.append("Published and released assembly B with one exact newer component pin")

            # A fresh workspace forces exact downloads instead of relying on the current cache.
            for document in (assembly_b, assembly_a, part_b, part_a):
                app.closeDocument(document.Name)
            historical_root = case / "historical"
            historical_root.mkdir()
            settings.save_workspace(historical_root, url, Session.user["id"])
            command("Download")
            browser = browser_panel._dock.view
            browser.query.setText(original["item_number"])

            def wait_for(predicate, label):
                deadline = monotonic() + 20
                while monotonic() < deadline:
                    ui.QtWidgets.QApplication.processEvents()
                    if predicate():
                        return
                    sleep(0.02)
                raise AssertionError(f"{label}: {browser.status.text()}")

            def revision_indexes():
                return [
                    i
                    for i in range(browser.revision.count())
                    if (browser.revision.itemData(i) or {}).get("id") == assembly_a_pin[0]
                ]

            wait_for(revision_indexes, "Released revision A did not load")
            browser.revision.setCurrentIndex(revision_indexes()[0])
            wait_for(browser.open_button.isEnabled, "Browser Open did not become available")
            browser.open_button.click()
            wait_for(
                lambda: app.ActiveDocument is not None and not Session.busy,
                "Browser did not open revision A",
            )
            reopened = app.ActiveDocument
            assert pin(reopened) == assembly_a_pin
            assert pin(reopened.Component.LinkedObject.Document) == part_a_pin
            assert abs(reopened.Component.Shape.Volume - 1000) < 1e-6
            verify_bom(assembly_a_pin, part_a_pin)
            checks.append(
                "Browser Open retrieved released A in a fresh workspace with its BOM, pins and geometry"
            )
            for document in list(app.listDocuments()):
                app.closeDocument(document)
            if os.environ.get("FORGEPDM_QA_SAVE_AS") == "1":
                endpoint = f"/api/v1/revisions/{assembly_a_pin[0]}/save-as"
                selection = {"name": "Copied fixture", "duplicate_revision_ids": [part_a_pin[0]]}
                plan = request(client._json_request, "POST", endpoint + "/preview", selection)
                result = request(
                    client._json_request, "POST", endpoint, dict(selection, plan_id=plan["plan_id"])
                )
                browser.query.setText(result["number"])
                wait_for(
                    lambda: (
                        (browser.revision.currentData() or {}).get("id") == result["revision_id"]
                        and browser.open_button.isEnabled()
                    ),
                    "Copy unavailable",
                )
                browser.open_button.click()
                wait_for(
                    lambda: app.ActiveDocument is not None and not Session.busy, "Copy did not open"
                )
                copied = app.ActiveDocument
                child = copied.Component.LinkedObject.Document
                assert (
                    pin(copied)[0] == copied.ForgePDM_Metadata.RevisionId == result["revision_id"]
                )
                assert pin(child)[0] == child.ForgePDM_Metadata.RevisionId != part_a_pin[0]
                assert child.ForgePDM_Metadata.ItemNumber == plan["rows"][1]["target_number"]
                assert abs(copied.Component.Shape.Volume - 1000) < 1e-6
                verify_bom(pin(copied), pin(child))
                verify_bom(assembly_a_pin, part_a_pin)
                checks.append(
                    "Save As reopened with new assembly and part identities, matching geometry, links and BOM, and unchanged original pins"
                )
                for document in list(app.listDocuments()):
                    app.closeDocument(document)
            command("Logout")

    return {"checks": checks, "warnings": sorted(set(warnings))}
