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

    case = Path(directory).resolve()
    assert case.name.startswith("forgepdm-frame-")
    assert Path(os.environ["FREECAD_USER_HOME"]).resolve().is_relative_to(case)
    assert not App.listDocuments(), "Use an empty isolated FreeCAD process"
    from freecad.forgepdm.session import Session

    assert Session.client is None, "Use a signed-out isolated profile"
    import Part
    from freecad.frameforge import profile, trimmed_profile, extruded_cutout, parametric_line
    from freecad.forgepdm import frameforge as ff, workspace as ws

    doc = App.newDocument("FrameGeometry")
    sketch = doc.addObject("Sketcher::SketchObject", "Skeleton")
    sketch.addGeometry(Part.LineSegment(App.Vector(0, 0, 0), App.Vector(500, 0, 0)), False)
    beam = doc.addObject("Part::FeaturePython", "Beam")
    beam.addExtension("Part::AttachExtensionPython")
    beam.MapMode = "NormalToEdge"
    beam.AttachmentSupport = (sketch, ["Edge1"])
    profile.Profile(
        beam,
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
        link_sub=(sketch, ["Edge1"]),
        init_offset_a=10,
    )
    doc.recompute()
    plane = doc.addObject("Part::Feature", "TrimPlane")
    bounds = beam.Shape.BoundBox
    (case / "bbox.json").write_text(
        json.dumps(
            {
                "box": [
                    bounds.XMin,
                    bounds.XMax,
                    bounds.YMin,
                    bounds.YMax,
                    bounds.ZMin,
                    bounds.ZMax,
                ],
                "placement": str(beam.Placement),
            }
        )
    )
    normal = App.Vector(1, 0, 0) if bounds.XLength > bounds.ZLength else App.Vector(0, 0, 1)
    point = bounds.Center + normal * max(bounds.XLength, bounds.ZLength) * 0.2
    plane.Shape = Part.Plane(point, normal).toShape(-1000, 1000, -1000, 1000)
    trim = doc.addObject("Part::FeaturePython", "Trim")
    trimmed_profile.TrimmedProfile(trim)
    trim.TrimmedBody = beam
    trim.TrimmingBoundary = [(plane, ["Face1"])]
    trim.TrimmedProfileType = "End Trim"
    trim.CutType = "Simple fit"
    doc.recompute()
    assert trim.Shape.isValid() and trim.Shape.Volume > 0
    face_index = max(range(len(trim.Shape.Faces)), key=lambda i: trim.Shape.Faces[i].Area)
    face = trim.Shape.Faces[face_index]
    normal = face.normalAt(0.5, 0.5)
    hole_sketch = doc.addObject("Sketcher::SketchObject", "HoleSketch")
    hole_sketch.Placement = App.Placement(
        face.CenterOfMass, App.Rotation(App.Vector(0, 0, 1), normal)
    )
    hole_sketch.addGeometry(Part.Circle(App.Vector(0, 0, 0), App.Vector(0, 0, 1), 4), False)
    hole = doc.addObject("Part::FeaturePython", "Hole")
    extruded_cutout.ExtrudedCutout(hole, hole_sketch, (trim, ["Face" + str(face_index + 1)]))
    doc.recompute()
    assert hole.Shape.isValid() and 0 < hole.Shape.Volume < trim.Shape.Volume
    cross = doc.addObject("Sketcher::SketchObject", "CustomSection")
    for a, b in [((0, 0), (30, 0)), ((30, 0), (30, 20)), ((30, 20), (0, 20)), ((0, 20), (0, 0))]:
        cross.addGeometry(
            Part.LineSegment(App.Vector(a[0], a[1], 0), App.Vector(b[0], b[1], 0)), False
        )
    p1 = doc.addObject("Part::Feature", "VertexA")
    p1.Shape = Part.Vertex(App.Vector(0, 200, 0))
    p2 = doc.addObject("Part::Feature", "VertexB")
    p2.Shape = Part.Vertex(App.Vector(300, 200, 0))
    line = doc.addObject("Part::FeaturePython", "ParametricLine")
    parametric_line.ParametricLine(line)
    line.Vertex1 = (p1, ["Vertex1"])
    line.Vertex2 = (p2, ["Vertex1"])
    custom = doc.addObject("Part::FeaturePython", "CustomBeam")
    custom.addExtension("Part::AttachExtensionPython")
    custom.MapMode = "NormalToEdge"
    custom.AttachmentSupport = (line, ["Edge1"])
    profile.Profile(
        custom,
        30,
        20,
        0,
        0,
        0,
        0,
        300,
        1,
        0,
        False,
        0,
        0,
        "Steel",
        "Custom Profile",
        "30x20",
        False,
        link_sub=(line, ["Edge1"]),
        custom_profile=cross,
    )
    doc.recompute()
    # Two supported skeleton edges meet at a corner for native End Miter.
    corner = doc.addObject("Sketcher::SketchObject", "Corner")
    corner.addGeometry(Part.LineSegment(App.Vector(0, 400, 0), App.Vector(400, 400, 0)), False)
    corner.addGeometry(Part.LineSegment(App.Vector(0, 400, 0), App.Vector(0, 800, 0)), False)
    corner_beams = []
    for index in (1, 2):
        obj = doc.addObject("Part::FeaturePython", "CornerBeam" + str(index))
        obj.addExtension("Part::AttachExtensionPython")
        obj.MapMode = "NormalToEdge"
        obj.AttachmentSupport = (corner, ["Edge" + str(index)])
        profile.Profile(
            obj,
            40,
            40,
            2,
            2,
            0,
            0,
            400,
            2.4,
            0,
            False,
            0,
            0,
            "Steel",
            "Square Hollow",
            "40x40x2",
            False,
            link_sub=(corner, ["Edge" + str(index)]),
        )
        corner_beams.append(obj)
    doc.recompute()
    miter = doc.addObject("Part::FeaturePython", "Miter")
    trimmed_profile.TrimmedProfile(miter)
    miter.TrimmedBody = corner_beams[0]
    miter.TrimmingBoundary = [(corner_beams[1], ["Face1"])]
    miter.TrimmedProfileType = "End Miter"
    doc.recompute()
    assert miter.Shape.isValid() and 0 < miter.Shape.Volume <= corner_beams[0].Shape.Volume
    custom.ViewObject.Visibility = False
    report = ff.inspect(doc)
    assert {m["object_name"] for m in report["members"]} == {
        "Hole",
        "CustomBeam",
        "CornerBeam2",
        "Miter",
    }, report
    assert "ParametricLine" in report["authoring"] and "CustomSection" in report["authoring"]
    assert report["members"][0]["finished_volume_mm3"] > 0
    doc.saveAs(str(case / "source.FCStd"))
    if doc.HasPendingTransaction:
        doc.commitTransaction()
    Gui.getDocument(doc.Name).Modified = False
    # A native frame skeleton is authoring geometry even inside Assembly.
    from freecad.forgepdm import cad

    assembly = doc.addObject("Assembly::AssemblyObject", "Assembly")
    assembly.Group = [
        sketch,
        beam,
        trim,
        hole_sketch,
        hole,
        cross,
        line,
        custom,
        corner,
        *corner_beams,
        miter,
    ]
    assert cad.capture_bom(doc, allow_incomplete=True) == []
    doc.recompute()
    doc.save()
    if doc.HasPendingTransaction:
        doc.commitTransaction()
    Gui.getDocument(doc.Name).Modified = False
    source_hash = ws.digest(doc.FileName)[0]
    for m in report["members"]:
        ff.stage_member(
            doc, m, case / (m["object_name"] + "-" + source_hash[:8] + ".FCStd"), source_hash
        )
    assert ws.digest(doc.FileName)[0] == source_hash
    (case / "report.json").write_text(
        json.dumps(
            {
                "checks": [
                    "Native offset profile",
                    "Consumed skeleton/cutout sketches inside Assembly are excluded from member BOM",
                    "Native skeleton-connected End Miter",
                    "Skeleton and ParametricLine support",
                    "Trim and cutout chain resolves only final physical member",
                    "Custom section geometry stages as standalone member",
                    "Hidden final member included",
                    "Source saved bytes preserved during staging",
                ],
                "report": report,
            },
            indent=2,
        )
    )
    (case / "failure.txt").unlink(missing_ok=True)
    App.closeDocument(doc.Name)
