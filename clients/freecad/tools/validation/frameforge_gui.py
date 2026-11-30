"""Read-only native adapter/staging acceptance in a separate profile and process."""


def run(App, Gui, directory):
    import json
    import os
    from pathlib import Path
    from freecad.forgepdm.ui import QtWidgets

    case = Path(directory).resolve()
    assert case.name.startswith("forgepdm-frameforge-qa")
    assert Path(os.environ["FREECAD_USER_HOME"]).is_relative_to(case)
    assert not App.listDocuments()
    from freecad.frameforge import profile
    from freecad.forgepdm import frameforge
    from freecad.forgepdm.frameforge_ui import FrameForgeReview

    doc = App.newDocument("Fixture")
    obj = doc.addObject("Part::FeaturePython", "Beam")
    obj.addExtension("Part::AttachExtensionPython")
    profile.Profile(
        obj,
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
    doc.recompute()
    doc.saveAs(str(case / "fixture.FCStd"))
    if doc.HasPendingTransaction:
        doc.commitTransaction()
    Gui.getDocument(doc.Name).Modified = False
    before = (doc.isTouched(), Gui.getDocument(doc.Name).Modified, obj.Shape.Volume, obj.PID)
    report = frameforge.inspect(doc)
    assert len(report["members"]) == 1, report
    assert report["members"][0]["finished_length_mm"] > 0
    from freecad.forgepdm import workspace
    from uuid import uuid4

    saved_hash = workspace.digest(doc.FileName)[0]
    staged = frameforge.stage_member(
        doc, report["members"][0], case / (uuid4().hex + ".FCStd"), saved_hash
    )
    assert staged["byte_size"] > 0 and workspace.digest(doc.FileName)[0] == saved_hash
    assert App.ActiveDocument is doc
    assert (
        doc.isTouched(),
        Gui.getDocument(doc.Name).Modified,
        obj.Shape.Volume,
        obj.PID,
    ) == before
    obj.ViewObject.Visibility = False
    assert len(frameforge.inspect(doc)["members"]) == 1
    dialog = FrameForgeReview(None, report)
    dialog.show()
    QtWidgets.QApplication.processEvents()
    dialog.grab().save(str(case / "review.png"))
    dialog.close()
    dialog.deleteLater()
    assert obj.Shape.Volume == before[2] and obj.PID == before[3]
    report["native_checks"] = [
        "Native FrameForge 0.2.1 solid and fabrication metadata recognized",
        "Dependency-free member geometry staged without source mutation",
        "Active document, source saved bytes and dirty flags preserved",
        "Hidden finished member retained",
        "Read-only review dialog rendered",
    ]
    (case / "report.json").write_text(json.dumps(report, indent=2))
    (case / "failure.txt").unlink(missing_ok=True)
    App.closeDocument(doc.Name)
