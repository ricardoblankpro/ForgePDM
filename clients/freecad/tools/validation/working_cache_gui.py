"""Run in an isolated FreeCAD GUI against a disposable loopback backend."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path


def run(App, Gui, client, directory, password):
    from freecad.forgepdm import commands as c, working_cache as cache, workspace as ws
    from freecad.forgepdm.session import Session
    from freecad.forgepdm.jobs import Context
    from unittest.mock import patch

    directory = Path(directory).resolve()
    assert directory.is_relative_to(Path("/tmp")) and not App.listDocuments()
    assert client.base_url.startswith("http://127.0.0.1:") and not client.base_url.endswith(":8000")
    checks = []

    with ThreadPoolExecutor(1) as worker:

        def http(f, *args):
            return worker.submit(f, *args).result()

        def execute(workflow):
            response = None
            try:
                request = next(workflow)
                while True:
                    try:
                        response = http(request.execute, Context())
                    except BaseException as error:
                        request = workflow.throw(error)
                    else:
                        request = workflow.send(response)
            except StopIteration as done:
                return done.value

        def choice(title, message, options, *args):
            return "Discard and release" if "Discard and release" in options else options[0]

        user = http(client.login, "editor", password)
        Session.client, Session.user = client, user
        project = next(
            row
            for row in http(client.list_projects)["items"]
            if row["project_number"] == "PRJ-TEST"
        )

        def create(kind):
            item = http(client.create_item, kind, "Cache fixture", project["id"])
            doc = App.newDocument("CacheFixture")
            c._set_metadata(
                doc,
                ItemId=item["id"],
                RevisionId=item["current_revision_id"],
                ItemNumber=item["number"],
                RevisionLabel="A",
                ServerUrl=client.base_url,
            )
            c._register_cache_path(client, doc, directory)
            return doc, item["current_revision_id"]

        with (
            patch.object(c, "ask_choice", choice),
            patch.object(c, "information", lambda *a: None),
            patch.object(c, "warning", lambda *a: None),
        ):
            p, part = create("part")
            box = p.addObject("Part::Box", "Box")
            p.recompute()
            c._save_document(p)
            a, assembly = create("assembly")
            link = a.addObject("App::Link", "Component")
            link.LinkedObject = box
            a.recompute()
            c._save_document(a)
            execute(c.UploadAssemblyGraphCommand().action())
            assert http(client.get_checkout, part) and http(client.get_checkout, assembly)
            assert len(App.listDocuments()) == 2
            checks.append("Upload All publishes linked components and retains both checkouts")
            App.setActiveDocument(p.Name)
            box.Length = 25
            p.recompute()
            execute(c.CheckoutCommand().action())
            assert App.ActiveDocument is p and box.Length.Value == 25
            App.setActiveDocument(a.Name)
            a.recompute()
            assert abs(link.Shape.Volume - 2500) < 1e-6
            checks.append("Renewed checkout retains unsaved local geometry and native parent link")
            original_publish = client.upload_part_checkin

            def fail_parent(path, operation):
                if operation["revision_id"] == assembly:
                    raise RuntimeError("fixture interruption")
                return original_publish(path, operation)

            with patch.object(client, "upload_part_checkin", fail_parent):
                try:
                    execute(c.CheckInAssemblyGraphCommand().action())
                except ws.WorkspaceError as error:
                    assert "fixture interruption" in str(error), str(error)
                else:
                    raise AssertionError("parent failure was not exercised")
            count = len(http(client.list_datasets, part))
            execute(c.CheckInAssemblyGraphCommand().action())
            assert (
                len(http(client.list_datasets, part)) == count
                and not http(client.get_checkout, assembly)
                and not http(client.get_checkout, part)
            )
            checks.append(
                "Check In All resumes after parent failure without duplicating the child upload"
            )
            for rid in (part, assembly):
                http(client.acquire_checkout, rid)
            counts = [len(http(client.list_datasets, rid)) for rid in (part, assembly)]
            execute(c.CheckInAssemblyGraphCommand().action())
            assert counts == [len(http(client.list_datasets, rid)) for rid in (part, assembly)]
            assert all(http(client.get_checkout, rid) is None for rid in (part, assembly))
            checks.append("Unchanged checkouts released without creating datasets")
            original_part = p.FileName
            original_parent = ws.binding(a.FileName, client.base_url)["entry"]
            App.closeDocument(a.Name)
            App.closeDocument(p.Name)
            fresh = directory / "second-workspace"
            a = execute(cache.open_revision(c, client, fresh, assembly))
            p = a.Component.LinkedObject.Document
            assert execute(cache.open_revision(c, client, fresh, part)) is p
            assert len(App.listDocuments()) == 2
            execute(c.CheckoutCommand().action())
            p.Box.Length = 40
            p.recompute()
            App.setActiveDocument(a.Name)
            a.recompute()
            assert abs(a.Component.Shape.Volume - 4000) < 1e-6
            execute(c.CheckoutCommand().action())
            execute(c.CancelCheckoutAllCommand().action())
            assert (
                abs(a.Component.Shape.Volume - 2500) < 1e-6
                and a.Component.LinkedObject.Document is p
            )
            assert all(http(client.get_checkout, rid) is None for rid in (part, assembly))
            checks.append(
                "Fresh workspace reuses the linked document and Cancel Check Out All restores geometry in place"
            )
            assert len(App.listDocuments()) == 2
            peer = App.openDocument(original_part)
            execute(c.CheckoutCommand().action())
            peer.Box.Length = 30
            peer.recompute()
            execute(c.CheckInAssemblyGraphCommand().action())
            App.closeDocument(peer.Name)
            a.addObject("App::FeaturePython", "Unpublished")
            try:
                execute(cache.open_revision(c, client, fresh, assembly))
            except ws.WorkspaceError as error:
                assert "edits block refresh" in str(error), str(error)
            else:
                raise AssertionError("dirty parent was overwritten")
            assert abs(p.Box.Length.Value - 25) < 1e-6
            a.restore()
            assert execute(cache.open_revision(c, client, fresh, assembly)) is a
            assert a.Component.LinkedObject.Document is p and abs(p.Box.Length.Value - 30) < 1e-6
            checks.append(
                "New same-revision upload refreshes the existing component after dirty-parent protection"
            )
            execute(
                c._open_selected_configuration(
                    client,
                    dict(
                        intent="as_saved",
                        revision={"id": assembly, "label": "A"},
                        dataset={"id": original_parent["dataset_id"]},
                        file={"id": original_parent["file_id"]},
                        item={"number": original_parent["item_number"]},
                        workspace=str(fresh),
                    ),
                )
            )
            historical = App.ActiveDocument
            assert historical is not a and abs(historical.Component.Shape.Volume - 2500) < 1e-6
            assert abs(a.Component.Shape.Volume - 3000) < 1e-6
            checks.append(
                "Open As Saved keeps the historical child pin alongside the current working geometry"
            )
            App.setActiveDocument(a.Name)
            execute(c.CheckoutCommand().action())
            template = (
                Path(App.getResourceDir())
                / "Mod/TechDraw/Templates/Default_Template_A4_Landscape.svg"
            )
            page = a.addObject("TechDraw::DrawPage", "Page")
            svg = a.addObject("TechDraw::DrawSVGTemplate", "Template")
            svg.Template = str(template)
            page.Template = svg
            view = a.addObject("TechDraw::DrawViewPart", "View")
            view.Source = [a.Component]
            view.Direction = (0, 0, 1)
            page.addView(view)
            view.X, view.Y = 140, 100
            meta = a.ForgePDM_Metadata
            if "AutomaticDrawingPDFs" not in meta.PropertiesList:
                meta.addProperty("App::PropertyBool", "AutomaticDrawingPDFs", "ForgePDM")
            meta.AutomaticDrawingPDFs = True
            p.Box.Length = 35
            p.recompute()
            a.recompute()
            tab_count = len(App.listDocuments())
            execute(c.UploadCommand().action())
            assert len(App.listDocuments()) == tab_count
            published = http(client.list_drawings, assembly)[0]
            entry = ws.binding(a.FileName, client.base_url)["entry"]
            assert published["source_file_id"] == entry["file_id"] and len(published["pages"]) == 1
            assert http(client.get_checkout, part)["user_id"] == user["id"]
            assert (
                entry["references"][0]["target_file_id"]
                == ws.binding(p.FileName, client.base_url)["entry"]["file_id"]
            )
            checks.append(
                "Ordinary Upload offers All, acquires the missing component checkout and publishes the assembly PDF with its exact updated child"
            )
    return checks
