"""Isolated native welding-symbol roundtrip with original SVG paths unavailable."""


def run(App, Gui, directory):
    import hashlib
    import json
    import os
    from pathlib import Path
    import time
    from zipfile import ZipFile

    import TechDrawGui
    import freecad.forgepdm as package
    from freecad.forgepdm import cad, commands, fcstd, ui
    from freecad.forgepdm.session import Session

    case = Path(directory).resolve()
    assert case.is_relative_to("/tmp")
    assert Path(os.environ["FREECAD_USER_HOME"]).resolve().is_relative_to(case)
    assert not App.listDocuments() and Session.client is None
    report = {
        "addon": package.__version__,
        "freecad": App.Version(),
        "qt": ui.QtCore.qVersion(),
        "scope": "Separate temporary FreeCAD process/profile; fixture CAD only; no HTTP requests",
        "checks": [],
    }

    def check(label, value):
        assert value, label
        report["checks"].append(label)
        (case / "progress.json").write_text(json.dumps(report, indent=2) + "\n")

    def settle(document):
        deadline = time.monotonic() + 20
        while True:
            document.recompute()
            ui.QtWidgets.QApplication.processEvents()
            view = document.getObject("Front")
            if view.getVisibleEdges():
                break
            assert time.monotonic() < deadline, "Drawing projection timed out"
            time.sleep(0.01)
        cad.settle_techdraw(document)

    template_path = case / "sheet.svg"
    template_path.write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" width="210mm" height="148mm" '
        'viewBox="0 0 210 148"><rect x="5" y="5" width="200" height="138" '
        'fill="none" stroke="black"/><text x="10" y="138">Welding fixture</text></svg>'
    )
    blank_path, fillet_path = case / "blank.svg", case / "fillet.svg"
    root = '<svg xmlns="http://www.w3.org/2000/svg" width="64" height="64" viewBox="0 0 64 64">'
    blank_path.write_text(root + "</svg>")
    fillet_path.write_text(
        root + '<path d="M 2,2 L 2,62 L 62,2 Z" fill="none" stroke="black" stroke-width="2"/></svg>'
    )

    document = App.newDocument("WeldingFixture")
    box = document.addObject("Part::Box", "Box")
    box.Length, box.Width, box.Height = 60, 20, 15
    page = document.addObject("TechDraw::DrawPage", "Page")
    template = document.addObject("TechDraw::DrawSVGTemplate", "Template")
    template.Template = str(template_path)
    page.Template = template
    view = document.addObject("TechDraw::DrawViewPart", "Front")
    view.Source = [box]
    view.Direction = (0, -1, 0)
    view.X, view.Y = 80, 70
    page.addView(view)
    leader = document.addObject("TechDraw::DrawLeaderLine", "Leader")
    leader.LeaderParent = view
    leader.WayPoints = [App.Vector(0, 0, 0), App.Vector(20, 20, 0), App.Vector(55, 20, 0)]
    page.addView(leader)
    weld = document.addObject("TechDraw::DrawWeldSymbol", "Weld")
    weld.Leader = leader
    weld.AllAround = True
    page.addView(weld)
    tiles = [o for o in document.Objects if o.TypeId == "TechDraw::DrawTileWeld"]
    check("Native weld creates both tile objects", len(tiles) == 2)
    for tile in tiles:
        tile.SymbolFile = str(fillet_path if tile.TileRow == -1 else blank_path)
        if tile.TileRow == -1:
            tile.LeftText = "3"
    settle(document)
    source = case / "source.FCStd"
    document.saveAs(str(source))
    original_hash = hashlib.sha256(source.read_bytes()).hexdigest()
    fcstd.validate(source, [])
    check("Native saved welding symbols pass CAD validation", True)
    with ZipFile(source) as archive:
        check(
            "Both native symbol SVGs are embedded",
            all(Path(tile.SymbolIncluded).name in archive.namelist() for tile in tiles),
        )
    Gui.activeDocument().getObject(page.Name).show()
    ui.QtWidgets.QApplication.processEvents()
    TechDrawGui.exportPageAsPdf(page, str(case / "before.pdf"))

    for path in (template_path, blank_path, fillet_path):
        path.rename(path.with_suffix(".unavailable"))
    check(
        "Original template and both symbol paths are unavailable",
        all(not p.exists() for p in (template_path, blank_path, fillet_path)),
    )
    destination = case / "reconstructed.FCStd"
    fcstd.rewrite(source, destination, [], {})
    fcstd.validate(destination, [])
    with ZipFile(source) as before, ZipFile(destination) as after:
        check(
            "Workspace reconstruction retains every embedded asset byte",
            all(before.read(n) == after.read(n) for n in before.namelist() if n != "Document.xml"),
        )
    App.closeDocument(document.Name)
    configuration = {
        "directory": str(case),
        "ledger": {
            "server_url": "http://127.0.0.1:1",
            "root_file_id": "fixture",
            "order": ["fixture"],
            "documents": [
                {
                    "file_id": "fixture",
                    "path": destination.name,
                    "item_id": "fixture-item",
                    "revision_id": "fixture-revision",
                    "item_number": "P000001",
                    "revision_label": "A",
                    "references": [],
                }
            ],
        },
    }
    restored = cad.open_configuration(configuration, commands._set_metadata)["root"]
    settle(restored)
    restored_tiles = [o for o in restored.Objects if o.TypeId == "TechDraw::DrawTileWeld"]
    check(
        "Both weld tiles reopen from embedded files without source SVGs",
        len(restored_tiles) == 2 and all(Path(t.SymbolIncluded).is_file() for t in restored_tiles),
    )
    check(
        "Weld leader, size text and all-around symbol survive",
        restored.Weld.Leader is restored.Leader
        and restored.Weld.AllAround
        and any(t.LeftText == "3" for t in restored_tiles),
    )
    check(
        "Managed restoration renders from embedded SVGs and leaves a clean document",
        all(
            Path(t.SymbolFile).read_bytes() == Path(t.SymbolIncluded).read_bytes()
            for t in restored_tiles
        )
        and not cad.document_modified(restored),
    )
    Gui.activeDocument().getObject(restored.Page.Name).show()
    ui.QtWidgets.QApplication.processEvents()
    TechDrawGui.exportPageAsPdf(restored.Page, str(case / "after.pdf"))
    for name in ("before.pdf", "after.pdf"):
        content = (case / name).read_bytes()
        check(
            name + " is a complete PDF",
            content.startswith(b"%PDF-") and b"%%EOF" in content[-1024:],
        )
    restored_tiles[1].LeftText = "4"
    settle(restored)
    edited = case / "edited.FCStd"
    restored.saveAs(str(edited))
    fcstd.validate(edited, [])
    check("Edited welding symbols can be saved and validated without source SVGs", True)
    check(
        "Source CAD bytes were preserved",
        hashlib.sha256(source.read_bytes()).hexdigest() == original_hash,
    )
    report["status"] = "passed"
    (case / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    return report
