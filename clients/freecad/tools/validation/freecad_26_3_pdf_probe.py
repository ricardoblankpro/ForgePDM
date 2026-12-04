"""Reproduce the native 26.3 PDF crash in a disposable FreeCAD process only.

Call run(App, Gui, CASE_DIR, show_page=False) with a temporary profile under
CASE_DIR. The hidden-page case intentionally exercises a native SIGSEGV; the
caller owns process isolation, exit-code capture and optional debugger output.
No ForgePDM modules, server or engineering documents are used by this probe.
"""


def run(App, Gui, directory, *, show_page=False):
    import json
    import os
    from pathlib import Path

    import TechDrawGui
    from PySide import QtCore

    case = Path(directory).resolve()
    assert case.is_relative_to(Path("/tmp"))
    assert Path(os.environ["FREECAD_USER_HOME"]).resolve().is_relative_to(case)
    assert Path(App.getUserAppDataDir()).resolve().is_relative_to(case)
    assert not App.listDocuments(), "Use a separate empty FreeCAD process"
    case.mkdir(parents=True, exist_ok=True)
    result = dict(freecad=App.Version(), show_page=show_page)
    report = case / "native-pdf-probe.json"
    document = App.newDocument("NativePDFProbe")
    box = document.addObject("Part::Box", "Box")
    page = document.addObject("TechDraw::DrawPage", "Page")
    template = document.addObject("TechDraw::DrawSVGTemplate", "Template")
    svg = case / "template.svg"
    svg.write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" width="297mm" height="210mm" '
        'viewBox="0 0 297 210"><rect x="5" y="5" width="287" height="200" '
        'fill="none" stroke="black"/></svg>'
    )
    template.Template = str(svg)
    page.Template = template
    view = document.addObject("TechDraw::DrawViewPart", "View")
    view.Source = [box]
    page.addView(view)
    document.recompute()
    loop = QtCore.QEventLoop()
    QtCore.QTimer.singleShot(300, loop.quit)
    loop.exec()
    if show_page:
        page.ViewObject.show()
        Gui.updateGui()
    result["stage"] = "before native PDF export"
    report.write_text(json.dumps(result, indent=2))
    output = case / "native-probe.pdf"
    TechDrawGui.exportPageAsPdf(page, str(output))
    assert output.read_bytes().startswith(b"%PDF-")
    result.update(stage="export complete", passed=True)
    report.write_text(json.dumps(result, indent=2))
    App.closeDocument(document.Name)
    return result
