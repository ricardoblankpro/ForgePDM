"""Native picking of finished FrameForge members with overlapping authoring inputs.

Run in an empty isolated profile. CAD and pinned identities are disposable fixtures;
no HTTP or engineering-data mutation is performed.
"""


def run(App, Gui, directory):
    import json
    import os
    from pathlib import Path
    from uuid import uuid4
    import Part
    from freecad.forgepdm import (
        balloon_geometry as geometry,
        drawing_bom,
        drawing_balloons,
        cad,
        commands,
        frameforge,
    )
    from freecad.forgepdm.session import Session

    case = Path(directory).resolve()
    assert case.name.startswith("forgepdm-frame-")
    assert Path(os.environ["FREECAD_USER_HOME"]).resolve().is_relative_to(case)
    assert not App.listDocuments() and Session.client is None
    import importlib.util

    fixture_path = Path(__file__).with_name("frame_geometry_gui.py")
    spec = importlib.util.spec_from_file_location("frame_balloon_fixture", fixture_path)
    fixture = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fixture)
    fixture.run(App, Gui, directory)
    doc = App.openDocument(str(case / "source.FCStd"))
    App.setActiveDocument(doc.Name)
    root_id = str(uuid4())
    commands._set_metadata(
        doc,
        RevisionId=root_id,
        ItemId=str(uuid4()),
        ItemNumber="A-FIXTURE",
        RevisionLabel="A",
        ServerUrl="http://frame-balloon-fixture",
    )
    assembly = doc.getObject("Assembly")
    repeat = doc.addObject("App::Link", "RepeatedMember")
    repeat.setLink(doc.getObject("Hole"))
    repeat.Placement.Base = App.Vector(0, 1200, 0)
    assembly.addObject(repeat)
    doc.recompute()
    doc.getObject("CustomBeam").Visibility = False
    report = frameforge.inspect(doc)
    final_features = {row["feature_name"] for row in report["members"]}
    for name in set(report["authoring"]) - final_features:
        obj = doc.getObject(name)
        if obj.TypeId == "Part::FeaturePython":
            obj.Visibility = False
    identities = frameforge.identity_plan(doc, report)
    frameforge.apply_identities(doc, identities)
    members = {}
    for row in report["members"]:
        identity = identities[row["object_name"]]
        member = members.setdefault(
            identity["member_id"],
            dict(
                member_id=identity["member_id"],
                target_revision_id=str(uuid4()),
                occurrences=[],
                fabrication=row,
            ),
        )
        member["occurrences"].append(
            dict(
                occurrence_id=identity["occurrence_id"],
                object_name=row["object_name"],
                feature_name=row["feature_name"],
                placement=row["placement"],
            )
        )
    frameforge.restore_manifest(
        doc,
        dict(
            format=1,
            adapter=frameforge.VERSION,
            revision_id=root_id,
            members=list(members.values()),
        ),
    )
    page = doc.addObject("TechDraw::DrawPage", "Page")
    template = doc.addObject("TechDraw::DrawSVGTemplate", "Template")
    template_path = case / "template.svg"
    template_path.write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" width="297mm" height="210mm" viewBox="0 0 297 210"/>'
    )
    template.Template = str(template_path)
    page.Template = template
    view = doc.addObject("TechDraw::DrawViewPart", "View")
    view.Source = [assembly]
    view.Direction = (0, 0, 1)
    page.addView(view)
    doc.recompute()
    rows = geometry.components(view)
    assert {o.Name for o, _, _ in rows} == {r["object_name"] for r in report["members"]}
    assert all(rid is not None for _, rid, _ in rows)
    assert "CustomBeam" in {o.Name for o, _, _ in rows if not o.Visibility}
    frozen = dict(
        revision_id=root_id,
        item_number="A-FIXTURE",
        revision_label="A",
        view="direct",
        lines=[
            dict(
                component_revision_id=m["target_revision_id"],
                position=i,
                item_number="P-FIXTURE-" + str(i),
                revision_label="A",
                description="Native finished member",
                quantity=str(len(m["occurrences"])),
            )
            for i, m in enumerate(members.values(), 1)
        ],
    )
    table = drawing_bom.apply(doc, page, None, frozen, drawing_bom.DEFAULT, {}, 148.5, 40)
    balloon = doc.addObject("TechDraw::DrawViewBalloon", "Balloon")
    balloon.SourceView = view
    page.addView(balloon)
    doc.recompute()
    # Select a real point on the machined final member, whose untrimmed and
    # intermediate features overlap it exactly along the same projection ray.
    final = doc.getObject("Hole")
    contact = final.Shape.Vertexes[0].Point
    point = view.projectPoint(contact - view.getGeometricCenter())
    balloon.OriginX, balloon.OriginY = point.x, point.y
    candidates = geometry.candidates(balloon, drawing_bom.read_table(table))
    selected = next((o, line) for o, line in candidates if o.Name == final.Name)
    attachment = dict(component=selected[0].Name, geometry=geometry.evidence(balloon))
    drawing_balloons.bind(doc, page, balloon, table, drawing_bom.row_key(selected[1]), attachment)
    assert balloon.Text == str(selected[1]["position"])
    drawing_balloons.validate_attachment(balloon, json.loads(balloon.PDMBOMBinding))
    projections = doc.addObject("TechDraw::DrawProjGroup", "Projections")
    projections.Source = [assembly]
    projections.addProjection("Front")
    projected = projections.addProjection("FrontTopRight")
    page.addView(projections)
    doc.recompute()
    cad.settle_techdraw(doc)
    balloon.SourceView = doc.getObject(projected.Name)
    point = balloon.SourceView.projectPoint(contact - balloon.SourceView.getGeometricCenter())
    balloon.OriginX, balloon.OriginY = point.x, point.y
    candidates = geometry.candidates(balloon, drawing_bom.read_table(table))
    selected = next((o, line) for o, line in candidates if o.Name == final.Name)
    attachment = dict(component=selected[0].Name, geometry=geometry.evidence(balloon))
    drawing_balloons.bind(doc, page, balloon, table, drawing_bom.row_key(selected[1]), attachment)
    drawing_balloons.validate_attachment(balloon, json.loads(balloon.PDMBOMBinding))
    evidence = geometry.evidence(balloon)
    # A separate unregistered physical part remains an obstruction even hidden.
    blocker = doc.addObject("Part::Feature", "UnregisteredPhysicalPart")
    blocker.Shape = Part.makeBox(2, 2, 2, contact - App.Vector(1, 1, 1))
    blocker.Visibility = False
    assembly.addObject(blocker)
    doc.recompute()
    try:
        geometry.candidates(balloon, drawing_bom.read_table(table))
    except ValueError as error:
        assert "without a pinned" in str(error)
    else:
        raise AssertionError("Unregistered obstruction was silently ignored")
    doc.removeObject(blocker.Name)
    doc.recompute()
    assert geometry.evidence(balloon) == evidence
    cad.settle_techdraw(doc)
    import TechDrawGui

    TechDrawGui.exportPageAsPdf(page, str(case / "frame-balloon.pdf"))
    assert (case / "frame-balloon.pdf").stat().st_size > 100
    result = dict(
        checks=[
            "Trim/cutout chain and consumed sketches excluded from Assembly-source picking",
            "Finished members retain pinned P identities",
            "Hidden finished members and repeated links retained",
            "Real arrow on machined member resolves despite hidden overlapping inputs",
            "Native BOM expression and geometric attachment validate",
            "Isometric projection-group arrow resolves and validates the final member",
            "Native page exports to PDF with the linked balloon",
            "Hidden unregistered physical part still blocks automatic linking",
            "Removing obstruction restores unchanged attachment evidence",
        ],
        runtime=dict(FreeCAD=App.Version(), Qt=__import__("PySide").QtCore.qVersion()),
    )
    (case / "frame-balloon-report.json").write_text(json.dumps(result, indent=2))
    App.closeDocument(doc.Name)
