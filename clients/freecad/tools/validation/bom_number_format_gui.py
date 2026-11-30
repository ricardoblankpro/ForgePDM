"""Native numeric preferences, frozen table, balloon and PDF acceptance.

Run in a separate empty signed-out process with FREECAD_USER_HOME inside a new
/tmp/forgepdm-bom-numbers-qa* directory. Supply packaged ForgePDM on its namespace
path. No server is used and only disposable CAD/preferences are changed.
"""


def run(App, Gui, directory):
    import copy
    import json
    import os
    from pathlib import Path
    from uuid import uuid4

    import Part
    import TechDrawGui
    from freecad.forgepdm import drawing_bom, drawing_balloons, settings
    from freecad.forgepdm.preferences_ui import BOMPreferencesPage, register
    from freecad.forgepdm.session import Session
    from freecad.forgepdm.ui import QtWidgets

    case = Path(directory).resolve()
    assert case.name.startswith("forgepdm-bom-numbers-qa")
    assert Path(os.environ["FREECAD_USER_HOME"]).resolve().is_relative_to(case)
    assert not App.listDocuments() and Session.client is None
    register(Gui)
    preference = BOMPreferencesPage()
    preference.decimals.setValue(2)
    preference.trailing_zeros.setChecked(True)
    assert "1500.00" in preference.example.text()
    preference.saveSettings()
    assert settings.bom_number_format() == dict(version=1, decimals=2, trailing_zeros=True)
    preference.form.resize(650, 220)
    preference.form.show()
    QtWidgets.QApplication.processEvents()
    preference.form.grab().save(str(case / "preferences.png"))
    preference.form.close()
    preference.form.deleteLater()
    doc = App.newDocument("NumbersFixture")
    shape = doc.addObject("Part::Feature", "Box")
    shape.Shape = Part.makeBox(10, 20, 30)
    template_file = case / "template.svg"
    template_file.write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" width="297mm" height="210mm" viewBox="0 0 297 210"/>'
    )
    page = doc.addObject("TechDraw::DrawPage", "Page")
    template = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    template.Template = str(template_file)
    page.Template = template
    view = doc.addObject("TechDraw::DrawViewPart", "View")
    view.Source = [shape]
    view.Direction = (0, 0, 1)
    view.X, view.Y = 100, 140
    page.addView(view)
    report = dict(
        revision_id=str(uuid4()),
        item_number="A-FIXTURE",
        revision_label="A",
        token="frozen-evidence",
        view="direct",
        lines=[
            dict(
                component_revision_id=str(uuid4()),
                position=i + 1,
                item_number="P00000" + str(i + 1),
                revision_label="A",
                quantity="1",
                description="Steel tube",
                frame_length_mm=value,
                unit_mass="0.0012345",
            )
            for i, value in enumerate([1081.7, 1500.0000000000005, 1121.2000000000005])
        ],
    )
    original_report = copy.deepcopy(report)
    definition = drawing_bom.default_layout(settings.bom_number_format())
    definition["columns"] += [
        dict(field="frame_length_mm", heading="Length (mm)", width=30, align="right", unit="kg"),
        dict(field="unit_mass", heading="Mass", width=25, align="right", unit="g"),
    ]
    table = drawing_bom.apply(doc, page, None, report, definition, {}, 148.5, 50)
    assert drawing_bom.read_table(table)["format"] == 8
    assert "1500.00" in table.Symbol and "1081.70" in table.Symbol and "1121.20" in table.Symbol
    assert "0000000000005" not in table.Symbol
    assert drawing_bom.read_table(table)["report"] == original_report
    balloon = doc.addObject("TechDraw::DrawViewBalloon", "Balloon")
    balloon.SourceView = view
    page.addView(balloon)
    drawing_balloons.bind(doc, page, balloon, table, drawing_bom.row_key(report["lines"][0]))
    assert drawing_bom.read_table(table)["format"] == 8 and balloon.Text == "1"
    assert drawing_balloons.issues(page) == []
    settings.save_bom_number_format(dict(version=1, decimals=6, trailing_zeros=False))
    assert drawing_bom.read_table(table)["layout"]["number_format"] == dict(
        version=1, decimals=2, trailing_zeros=True
    )
    assert drawing_bom.read_table(table)["report"] == original_report
    doc.recompute()
    doc.saveAs(str(case / "source.FCStd"))
    Gui.getDocument(doc.Name).save()
    name = doc.Name
    table_name = table.Name
    App.closeDocument(name)
    restored = App.openDocument(str(case / "source.FCStd"))
    restored_table = restored.getObject(table_name)
    restored_page = restored.getObject("Page")
    assert drawing_bom.read_table(restored_table)["format"] == 8
    assert drawing_bom.read_table(restored_table)["report"] == original_report
    assert "1500.00" in restored_table.Symbol
    assert drawing_balloons.issues(restored_page) == []
    TechDrawGui.exportPageAsPdf(restored_page, str(case / "table.pdf"))
    assert (case / "table.pdf").read_bytes().startswith(b"%PDF-")
    (case / "report.json").write_text(
        json.dumps(
            dict(
                checks=[
                    "Native Workbench preference page registers and renders",
                    "Decimal/trailing-zero settings persist in native preferences",
                    "New tables use the shared format for length, quantity and converted mass",
                    "Floating-point tails are removed without modifying frozen numeric evidence",
                    "Format-8 manual balloon binding retains exact BOM Position and validates",
                    "Preference changes leave existing frozen table format unchanged",
                    "Save/reopen preserves format-8 numbers, source data and balloon links",
                    "Native PDF export accepts the formatted table",
                ],
                formatting=dict(version=1, decimals=2, trailing_zeros=True),
            ),
            indent=2,
        )
        + "\n"
    )
    (case / "failure.txt").unlink(missing_ok=True)
    App.closeDocument(restored.Name)
