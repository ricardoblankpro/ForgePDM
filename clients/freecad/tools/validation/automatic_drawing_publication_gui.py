"""Isolated native/HTTP acceptance for remembered automatic CAD/PDF publication."""


def run(App, Gui, directory):
    import json
    import os
    from concurrent.futures import ThreadPoolExecutor
    from pathlib import Path
    from xml.etree import ElementTree as ET
    from zipfile import ZipFile

    import freecad.forgepdm as package
    from freecad.forgepdm import (
        api,
        cad,
        commands,
        part_checkin,
        tasks,
        tree_observer,
        ui,
        workspace,
    )
    from freecad.forgepdm.jobs import WorkflowJob
    from freecad.forgepdm.session import Session
    from freecad.forgepdm.workbench import ForgePDMWorkbench

    case = Path(directory).resolve()
    assert case.is_relative_to("/tmp")
    assert Path(os.environ["FREECAD_USER_HOME"]).resolve().is_relative_to(case)
    assert not App.listDocuments() and Session.client is None
    assert Path(package.__file__).resolve().is_relative_to(case / "addon")
    config = json.loads((case / "connection.json").read_text())
    assert config["base_url"].startswith("http://127.0.0.1:") and ":8000" not in config["base_url"]
    report = dict(
        addon=package.__version__,
        freecad=App.Version(),
        qt=ui.QtCore.qVersion(),
        checks=[],
        scope="Separate temporary FreeCAD profile/process and disposable HTTP database/storage/workspace",
    )
    executor = ThreadPoolExecutor(max_workers=1)

    def worker(function, *args):
        future = executor.submit(function, *args)
        loop = ui.QtCore.QEventLoop()
        timer = ui.QtCore.QTimer()
        timer.timeout.connect(lambda: loop.quit() if future.done() else None)
        timer.start(10)
        if not future.done():
            loop.exec()
        timer.stop()
        return future.result()

    def check(label, value):
        assert value, label
        report["checks"].append(label)
        (case / "progress.json").write_text(json.dumps(report, indent=2) + "\n")

    def command(identifier):
        received = []
        original = tasks.run
        try:
            tasks.run = received.append
            Gui.runCommand(identifier)
        finally:
            tasks.run = original
        assert len(received) == 1, identifier
        job = WorkflowJob(received[0])
        loop = ui.QtCore.QEventLoop()
        timer = ui.QtCore.QTimer()

        def poll():
            job.poll()
            if job.done:
                loop.quit()

        timer.timeout.connect(poll)
        Session.busy = True
        try:
            job.start()
            timer.start(10)
            if not job.done:
                loop.exec()
        finally:
            timer.stop()
            Session.busy = False
        if job.error is not None:
            raise job.error

    preview_errors = []
    original_preview = commands.thumbnail_render.optional

    def preview(document):
        try:
            return commands.thumbnail_render.capture(document)
        except Exception as error:
            preview_errors.append(str(error))
            return None

    commands.thumbnail_render.optional = preview
    report["preview_errors"] = preview_errors
    client = api.ForgePDMClient(config["base_url"])
    originals = {name: getattr(commands, name) for name in ("information", "warning", "ask_choice")}
    messages, warnings = [], []
    report.update(messages=messages, warnings=warnings)
    try:
        user = worker(client.login, config["username"], config["password"])
        Session.set_client(client, user)
        Gui.addWorkbench(ForgePDMWorkbench())
        Gui.activateWorkbench("ForgePDMWorkbench")
        commands.information = lambda *args: messages.append(args[-1])
        commands.warning = lambda *args: warnings.append(args[-1])

        def no_prompt(*args):
            raise AssertionError("Unexpected per-operation confirmation: " + str(args[0]))

        commands.ask_choice = no_prompt
        client.creation_language = "en"
        template = (
            Path(App.getResourceDir()) / "Mod/TechDraw/Templates/Default_Template_A4_Landscape.svg"
        )
        assert template.is_file(), str(template)

        def make_document(kind, label, source=None):
            item = worker(client.create_item, kind, label, None)
            doc = App.newDocument(label.replace(" ", ""))
            if source is None:
                body = doc.addObject("Part::Box", "Box")
                body.Length = 40
                body.Width = 20
                body.Height = 10
            else:
                doc.saveAs(str(case / (doc.Name + "-initial.FCStd")))
                body = doc.addObject("App::Link", "Component")
                body.setLink(source)
            for i in range(2):
                page = doc.addObject("TechDraw::DrawPage", "Page" + str(i + 1))
                svg = doc.addObject("TechDraw::DrawSVGTemplate", "Template" + str(i + 1))
                svg.Template = str(template)
                page.Template = svg
                view = doc.addObject("TechDraw::DrawViewPart", "View" + str(i + 1))
                view.Source = [body]
                view.Direction = (0, 0, 1) if i == 0 else (0, -1, 0)
                page.addView(view)
                view.X = 140
                view.Y = 100
            commands._set_metadata(
                doc,
                ItemId=item["id"],
                RevisionId=item["current_revision_id"],
                ItemNumber=item["number"],
                RevisionLabel="A",
                ServerUrl=client.base_url,
            )
            path = worker(client.prepare_working, str(case / "workspace"))
            commands._save_managed_as(doc, path)
            Gui.getDocument(doc.Name).activeView().viewIsometric()
            Gui.getDocument(doc.Name).activeView().fitAll()
            return doc, body, item

        def set_option(value):
            accepted = []
            timer = ui.QtCore.QTimer()

            def accept():
                dialog = ui.QtWidgets.QApplication.activeModalWidget()
                if dialog is not None and dialog.windowTitle() == "Automatic Drawing PDFs":
                    checkbox = dialog.findChild(ui.QtWidgets.QCheckBox)
                    checkbox.setChecked(value)
                    accepted.append(True)
                    dialog.accept()
                    timer.stop()

            timer.timeout.connect(accept)
            timer.start(20)
            try:
                command("ForgePDM_AutomaticDrawingPDFs")
            finally:
                timer.stop()
            assert accepted == [True]

        def snapshots(revision):
            return [
                d
                for d in worker(client.list_datasets, revision)
                if d["dataset_type"] == "native_cad"
            ]

        doc, body, item = make_document("part", "Automatic PDF part")
        revision = item["current_revision_id"]
        set_option(True)
        check(
            "real options dialog enables the remembered native Boolean",
            doc.ForgePDM_Metadata.AutomaticDrawingPDFs,
        )
        command("ForgePDM_Upload")
        first = worker(client.list_drawings, revision)
        check(
            "ordinary registered Upload publishes both TechDraw pages",
            len(first) == 1 and len(first[0]["pages"]) == 2,
        )
        check(
            "Upload retains owned checkout and clean saved source",
            worker(client.get_checkout, revision)["user_id"] == user["id"]
            and not cad.document_modified(doc),
        )
        with ZipFile(doc.FileName) as archive:
            root = ET.fromstring(archive.read("Document.xml"))
            prop = root.find(
                "./ObjectData/Object[@name='ForgePDM_Metadata']/Properties/Property[@name='AutomaticDrawingPDFs']/Bool"
            )
            check(
                "automatic option is persisted in actual FCStd bytes",
                prop is not None and prop.get("value") == "true",
            )
        command("ForgePDM_CheckIn")
        published = worker(client.list_drawings, revision)
        check(
            "Check In stores a second complete PDF set then releases checkout",
            len(published) == 2 and worker(client.get_checkout, revision) is None,
        )
        check(
            "older PDF publications retain their original source file",
            any(p["source_file_id"] == first[0]["source_file_id"] for p in published),
        )
        command("ForgePDM_Checkout")
        original_upload = client.upload_part_checkin
        sent = []

        def lost(snapshot, operation):
            sent.append(operation["operation_id"])
            original_upload(snapshot, operation)
            raise api.ForgePDMError("Injected lost combined response", code="connection_failed")

        client.upload_part_checkin = lost
        try:
            command("ForgePDM_Upload")
        except api.ForgePDMError:
            pass
        else:
            raise AssertionError("Lost response was not surfaced")
        path = Path(doc.FileName)
        pending = json.loads((path.parent / part_checkin.JOURNAL).read_text())
        native_count = len(snapshots(revision))
        drawing_count = len(worker(client.list_drawings, revision))
        body.Width = 22
        saved_before = workspace.digest(path)
        client.upload_part_checkin = original_upload
        command("ForgePDM_Upload")
        check(
            "lost Upload response recovers without native/PDF duplication",
            len(sent) == 1
            and len(snapshots(revision)) == native_count
            and len(worker(client.list_drawings, revision)) == drawing_count,
        )
        check(
            "newer unsaved geometry is preserved by Upload recovery",
            body.Width.Value == 22
            and cad.document_modified(doc)
            and workspace.digest(path) == saved_before,
        )
        check(
            "recovery acknowledges the original frozen source intent",
            json.loads((path.parent / part_checkin.JOURNAL).read_text())["content_hash"]
            == pending["content_hash"],
        )
        from freecad.forgepdm import drawing_export

        original_export = drawing_export.export

        def broken(*args):
            raise RuntimeError("Injected PDF renderer failure")

        drawing_export.export = broken
        try:
            try:
                command("ForgePDM_Upload")
            except RuntimeError as error:
                assert "Injected PDF" in str(error)
            else:
                raise AssertionError("PDF failure was not surfaced")
        finally:
            drawing_export.export = original_export
        check(
            "PDF renderer failure publishes no CAD/PDF metadata and retains checkout",
            len(snapshots(revision)) == native_count
            and len(worker(client.list_drawings, revision)) == drawing_count
            and worker(client.get_checkout, revision) is not None,
        )
        command("ForgePDM_Upload")
        check(
            "retry after renderer correction publishes the new geometry cleanly",
            not cad.document_modified(doc)
            and len(worker(client.list_drawings, revision)) == drawing_count + 1,
        )
        record = workspace.binding(doc.FileName, client.base_url)["entry"]
        latest = worker(client.list_drawings, revision)[0]
        check(
            "latest PDFs point at the exact final native dataset/file/hash",
            (latest["source_dataset_id"], latest["source_file_id"], latest["source_content_hash"])
            == (record["dataset_id"], record["file_id"], record["working_hash"]),
        )
        check("automatic normal workflows emitted no preview/local-edit warnings", not warnings)
        set_option(False)
        count = len(worker(client.list_drawings, revision))
        command("ForgePDM_CheckIn")
        check(
            "disabling the option restores CAD-only Check In",
            len(worker(client.list_drawings, revision)) == count
            and worker(client.get_checkout, revision) is None,
        )
        assembly, link, parent = make_document("assembly", "Automatic PDF assembly", body)
        set_option(True)
        command("ForgePDM_Upload")
        parent_revision = parent["current_revision_id"]
        entry = workspace.binding(assembly.FileName, client.base_url)["entry"]
        manifest = worker(client.get_manifest, entry["dataset_id"])
        child = workspace.binding(doc.FileName, client.base_url)["entry"]
        check(
            "external component PDF rendering retains exact uploaded child pins",
            manifest["references"][0]["target_file_id"] == child["file_id"]
            and len(worker(client.list_drawings, parent_revision)[0]["pages"]) == 2,
        )
        check(
            "assembly source remains clean and owned copies are closed",
            not cad.document_modified(assembly)
            and set(App.listDocuments()) == {doc.Name, assembly.Name},
        )

        # Graph review remains explicit; PDF publication adds no page prompt.
        def graph_choice(title, prompt, choices, *args):
            if title == "Save and Publish Assembly Graph":
                return "Continue"
            if title in ("Upload Assembly Graph", "Check In Assembly Graph"):
                return "Publish"
            raise AssertionError("Unexpected graph prompt: " + title)

        commands.ask_choice = graph_choice
        command("ForgePDM_UploadAssemblyGraph")
        check(
            "graph Upload publishes automatic PDFs and retains root checkout",
            len(worker(client.list_drawings, parent_revision)) == 2
            and worker(client.get_checkout, parent_revision) is not None,
        )
        command("ForgePDM_CheckInAssemblyGraph")
        check(
            "graph Check In commits its PDFs before releasing root checkout",
            len(worker(client.list_drawings, parent_revision)) == 3
            and worker(client.get_checkout, parent_revision) is None,
        )
        report.update(
            status="passed",
            messages=messages,
            warnings=warnings,
            part_revision=revision,
            assembly_revision=parent_revision,
        )
        (case / "native-report.json").write_text(json.dumps(report, indent=2) + "\n")
        return report
    finally:
        commands.thumbnail_render.optional = original_preview
        for name, value in originals.items():
            setattr(commands, name, value)
        tree_observer.uninstall()
        Session.clear()
        executor.shutdown(wait=True)
