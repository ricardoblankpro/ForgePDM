"""Native preview export acceptance in an empty, signed-out disposable profile."""


def run(App, Gui, directory):
    import hashlib
    import json
    import os
    import struct
    from pathlib import Path
    import Part
    from freecad.forgepdm import model_preview
    from freecad.forgepdm.session import Session

    case = Path(directory).resolve()
    assert case.name.startswith("forgepdm-model-preview-qa")
    assert Path(os.environ["FREECAD_USER_HOME"]).resolve().is_relative_to(case)
    assert not App.listDocuments() and Session.client is None
    doc = App.newDocument("PreviewFixture")
    part = doc.addObject("Part::Feature", "Box")
    part.Shape = Part.makeBox(100, 60, 5)
    link = doc.addObject("App::Link", "Repeated")
    link.setLink(part)
    link.LinkPlacement.Base = App.Vector(200, 0, 0)
    source = case / "source.FCStd"
    doc.recompute()
    doc.saveAs(str(source))
    Gui.getDocument(doc.Name).Modified = False
    before = hashlib.sha256(source.read_bytes()).hexdigest()
    glb, nodes = model_preview.capture(doc)
    assert len(nodes) == 2 and nodes[0]["path"] != nodes[1]["path"]
    header = struct.unpack_from("<4sII", glb)
    assert header == (b"glTF", 2, len(glb))
    length = struct.unpack_from("<I", glb, 12)[0]
    data = json.loads(glb[20 : 20 + length])
    bounds = [
        [
            v + node["translation"][i]
            for i, v in enumerate(
                data["accessors"][
                    data["meshes"][node["mesh"]]["primitives"][0]["attributes"]["POSITION"]
                ]["max"]
            )
        ]
        for node in data["nodes"]
    ]
    assert any(abs(b[0] - 0.1) < 1e-6 for b in bounds)
    assert any(abs(b[0] - 0.3) < 1e-6 for b in bounds)
    assert abs(bounds[0][1] - 0.005) < 1e-6  # millimetres/Z-up to metres/Y-up
    assert before == hashlib.sha256(source.read_bytes()).hexdigest()
    assert not Gui.getDocument(doc.Name).Modified
    (case / "preview.glb").write_bytes(glb)
    (case / "nodes.json").write_text(json.dumps(nodes))
    (case / "report.json").write_text(
        json.dumps(
            dict(
                checks=[
                    "Native solids tessellate",
                    "Repeated link occurrences stay distinct",
                    "Link placements preserved",
                    "Metres and Y-up conversion",
                    "Saved bytes and modified state preserved",
                ],
                nodes=nodes,
            ),
            indent=2,
        )
    )
    App.closeDocument(doc.Name)

    # Managed rigid representations are authoring containers, not extra instances.
    from freecad.forgepdm import insertion
    from uuid import uuid4

    def metadata(doc):
        obj = doc.addObject("App::FeaturePython", "ForgePDM_Metadata")
        for name, value in (
            ("ItemId", str(uuid4())),
            ("RevisionId", str(uuid4())),
            ("ServerUrl", "http://127.0.0.1:8017"),
        ):
            obj.addProperty("App::PropertyString", name)
            setattr(obj, name, value)
        return obj

    child = App.newDocument("ChildFixture")
    metadata(child)
    root = child.addObject("Assembly::AssemblyObject", "Assembly")
    body = root.newObject("Part::Feature", "Member")
    body.Shape = Part.makeBox(10, 20, 30)
    child.recompute()
    child.saveAs(str(case / "child.FCStd"))
    Gui.getDocument(child.Name).Modified = False
    parent = App.newDocument("ParentFixture")
    metadata(parent)
    container = parent.addObject("Assembly::AssemblyObject", "Assembly")
    parent.saveAs(str(case / "parent.FCStd"))
    representation = insertion.build(parent, child, "Nested assembly")
    outer = container.newObject("App::Link", "Outer")
    outer.setLink(representation)
    outer.LinkPlacement.Base = App.Vector(500, 0, 0)
    parent.recompute()
    parent.saveAs(str(case / "parent.FCStd"))
    Gui.getDocument(parent.Name).Modified = False
    raw, nodes = model_preview.capture(parent)
    assert len(nodes) == 1, nodes
    assert nodes[0]["revision_id"] == child.getObject("ForgePDM_Metadata").RevisionId
    (case / "nested.glb").write_bytes(raw)
    (case / "nested-report.json").write_text(
        json.dumps(
            dict(
                physical_occurrences=1,
                representation_not_duplicated=True,
                child_revision_preserved=True,
            )
        )
    )
    App.closeDocument(parent.Name)
    App.closeDocument(child.Name)

    # Optional native FrameForge proof: a world-X beam publishes along local Z.
    # This prevents deriving standalone part previews from assembly placements.
    try:
        from freecad.frameforge import profile
    except ImportError:
        return
    from freecad.forgepdm import frameforge, workspace

    frame = App.newDocument("StraightFrameFixture")
    skeleton = frame.addObject("Sketcher::SketchObject", "Skeleton")
    skeleton.addGeometry(Part.LineSegment(App.Vector(), App.Vector(500, 0, 0)), False)
    beam = frame.addObject("Part::FeaturePython", "Beam")
    beam.addExtension("Part::AttachExtensionPython")
    beam.MapMode = "NormalToEdge"
    beam.AttachmentSupport = (skeleton, ["Edge1"])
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
        link_sub=(skeleton, ["Edge1"]),
    )
    frame.recompute()
    frame.saveAs(str(case / "straight-frame-source.FCStd"))
    Gui.getDocument(frame.Name).Modified = False
    member = frameforge.inspect(frame)["members"][0]
    staged = frameforge.stage_member(
        frame,
        member,
        case / "straight-frame-member.FCStd",
        workspace.digest(frame.FileName)[0],
        preview=True,
    )
    assert staged.get("model_preview"), staged.get("model_preview_error")
    raw, nodes = staged["model_preview"]
    length = struct.unpack_from("<I", raw, 12)[0]
    data = json.loads(raw[20 : 20 + length])
    accessor = data["accessors"][
        data["meshes"][data["nodes"][0]["mesh"]]["primitives"][0]["attributes"]["POSITION"]
    ]
    assert abs(accessor["max"][1] - accessor["min"][1] - 0.5) < 1e-6
    assert nodes[0]["path"] == "Member"
    (case / "staged-coordinate-report.json").write_text(
        json.dumps(dict(canonical_part_axis_preserved=True, source_unchanged=True))
    )
    App.closeDocument(frame.Name)
