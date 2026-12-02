"""Native preference persistence and PDF initialization in an isolated profile."""


def run(App, Gui, directory):
    import json
    import os
    from pathlib import Path
    from types import SimpleNamespace
    import TechDrawGui
    from freecad.forgepdm import settings, automatic_drawings, commands, cad, preferences_ui
    from freecad.forgepdm.session import Session

    case = Path(directory).resolve()
    assert Path(os.environ["FREECAD_USER_HOME"]).resolve().is_relative_to(case)
    assert not App.listDocuments() and Session.client is None
    checks = []
    p = settings._parameters()
    assert settings.automatic_pdf_default()
    legacy = App.newDocument("LegacyPreferencesFixture")
    commands._set_metadata(
        legacy, RevisionId="legacy", ItemId="legacy", ItemNumber="P-FIXTURE", RevisionLabel="A"
    )
    assert not automatic_drawings.enabled(legacy)
    new = App.newDocument("NewPreferencesFixture")
    commands._set_metadata(
        new, RevisionId="new", ItemId="new", ItemNumber="P-FIXTURE", RevisionLabel="A"
    )
    automatic_drawings.initialize_new(new)
    assert automatic_drawings.enabled(new)
    checks.append(
        "Real native legacy document stays disabled; new-item initialization defaults enabled"
    )
    box = new.addObject("Part::Box", "Box")
    page = new.addObject("TechDraw::DrawPage", "Page")
    template = new.addObject("TechDraw::DrawSVGTemplate", "Template")
    svg = case / "template.svg"
    svg.write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" width="297mm" height="210mm" viewBox="0 0 297 210"/>'
    )
    template.Template = str(svg)
    page.Template = template
    view = new.addObject("TechDraw::DrawViewPart", "View")
    view.Source = [box]
    page.addView(view)
    new.recompute()
    cad.settle_techdraw(new)
    TechDrawGui.exportPageAsPdf(page, str(case / "preferences.pdf"))
    assert (case / "preferences.pdf").stat().st_size > 100
    new.saveAs(str(case / "new.FCStd"))
    new.saveCopy(str(case / "revision-copy.FCStd"))
    p.SetBool("AutomaticDrawingPDFsDefault", False)
    assert automatic_drawings.enabled(new) and not automatic_drawings.enabled(legacy)
    copied = App.openDocument(str(case / "revision-copy.FCStd"))
    assert automatic_drawings.enabled(copied)
    automatic_drawings.initialize_new(copied)
    assert automatic_drawings.enabled(copied)
    checks.append(
        "Saved/revision-copy PDF choice survives global changes; real PDF export succeeds"
    )
    setattr(copied.getObject("ForgePDM_Metadata"), automatic_drawings.PROPERTY, False)
    p.SetBool("AutomaticDrawingPDFsDefault", True)
    automatic_drawings.initialize_new(copied)
    assert not automatic_drawings.enabled(copied)
    checks.append("Explicit document disable survives new global defaults")
    client = SimpleNamespace(base_url="http://native-fixture", description_language=None)
    Session.client = client
    Session.user = {"id": "actor", "username": "Fixture"}
    account = preferences_ui.ConnectionPreferencesPage()
    account.language.setCurrentIndex(account.language.findData("pt-BR"))
    account.workspace.setText(str(case / "future-workspace"))
    account.url.setText("http://next-fixture")
    account.saveSettings()
    assert client.description_language == "pt-BR" and client.base_url == "http://native-fixture"
    assert not (case / "future-workspace").exists()
    assert settings.description_language("http://native-fixture", "other") is None
    checks.append(
        "Native account language persists independently; default server changes do not switch live connection or create workspace"
    )
    Session.user = {"id": "other"}
    account.saveSettings()
    assert "Account changed" in account.message.text()
    checks.append("Native preferences reject stale account saves")
    from freecad.forgepdm.drawing_bom import default_layout

    layout = default_layout()
    layout["sort_order"] = "descending"
    p.SetString("DrawingBOMLayouts", json.dumps({"Shop": layout}))
    p.SetString("DefaultDrawingBOMLayout", "Shop")
    assert settings.default_drawing_layout()[0]["sort_order"] == "descending"
    p.SetString("DefaultDrawingBOMLayout", "missing")
    assert settings.default_drawing_layout()[1]
    checks.append(
        "Saved preset resolution and visible missing-preset fallback use native parameter store"
    )
    for d in (copied, new, legacy):
        App.closeDocument(d.Name)
    Session.client = None
    Session.user = None
    (case / "preferences-native.json").write_text(
        json.dumps(dict(checks=checks, FreeCAD=App.Version()), indent=2)
    )


def registration(App, Gui, directory):
    """Real Upload registration exercises the default at its actual call site."""
    import json
    import time
    from concurrent.futures import ThreadPoolExecutor
    from pathlib import Path
    from PySide import QtWidgets
    from freecad.forgepdm import api, commands, settings, automatic_drawings
    from freecad.forgepdm.jobs import WorkflowJob
    from freecad.forgepdm.session import Session

    case = Path(directory)
    config = json.loads((case / "connection.json").read_text())
    assert ":8000" not in config["base_url"]
    client = api.ForgePDMClient(config["base_url"])
    with ThreadPoolExecutor(max_workers=1) as pool:
        user = pool.submit(client.login, config["username"], config["password"]).result(timeout=20)
    Session.set_client(client, user)
    client.creation_language = "en"
    names = ("ask_choice", "information", "warning", "_select_record", "_choose_workspace")
    originals = {name: getattr(commands, name) for name in names}
    commands.ask_choice = lambda *a, **kw: "part"
    commands.information = lambda *a: None
    commands.warning = lambda *a: None

    def project(*a, **kw):
        if False:
            yield
        return {"id": None}

    commands._select_record = project
    commands._choose_workspace = lambda *a: str(case / "registration-workspace")
    results = []
    try:
        for enabled in (True, False):
            settings._parameters().SetBool("AutomaticDrawingPDFsDefault", enabled)
            doc = App.newDocument("RegisterPreference" + str(enabled))
            box = doc.addObject("Part::Box", "Box")
            page = doc.addObject("TechDraw::DrawPage", "Page")
            template = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
            template.Template = str(case / "template.svg")
            page.Template = template
            view = doc.addObject("TechDraw::DrawViewPart", "View")
            view.Source = [box]
            page.addView(view)
            doc.recompute()
            job = WorkflowJob(commands.UploadCommand().action())
            job.start()
            deadline = time.monotonic() + 90
            while not job.done and time.monotonic() < deadline:
                job.poll()
                QtWidgets.QApplication.processEvents()
                time.sleep(0.01)
            assert job.done
            if job.error:
                raise job.error
            assert automatic_drawings.enabled(doc) == enabled
            rid = doc.getObject("ForgePDM_Metadata").RevisionId
            with ThreadPoolExecutor(max_workers=1) as pool:
                drawings = pool.submit(client.list_drawings, rid).result(timeout=20)
            assert bool(drawings) == enabled, drawings
            results.append(dict(default=enabled, published_pdf=bool(drawings)))
            App.closeDocument(doc.Name)
    finally:
        for name, value in originals.items():
            setattr(commands, name, value)
        Session.client = None
        Session.user = None
    (case / "registration-native.json").write_text(json.dumps(results, indent=2))
