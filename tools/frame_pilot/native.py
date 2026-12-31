"""Disposable FreeCAD macro for the demo frame template."""

import copy
import itertools
import json
import math
import os
import traceback
from pathlib import Path

import FreeCAD as App
import FreeCADGui as Gui
from PySide import QtCore

SIZES = ("Length", "Width", "Height")
PARAMS = ("OverallX", "OverallY", "OverallZ")


def build(doc, frame):
    master = doc.addObject("App::VarSet", "Master")
    master.addProperty("App::PropertyString", "Template")
    master.Template = frame["template"]
    doc.Label = frame["variant"]
    for key, dim in zip(PARAMS, SIZES, strict=True):
        master.addProperty("App::PropertyLength", key)
        setattr(master, key, frame["requirements"][dim.lower()]["target_mm"])
    side, wall = frame["section_mm"], frame["wall_mm"]
    for axis, row in enumerate(frame["cuts"]):
        for index, name in enumerate(row["objects"]):
            outer = doc.addObject("Part::Box", "Outer")
            bore = doc.addObject("Part::Box", "Bore")
            for i, size in enumerate(SIZES):
                pos = "Placement.Base." + "xyz"[i]
                if i == axis:
                    end = 0 if axis == 2 else side
                    for box in (outer, bore):
                        box.setExpression(size, f"Master.{PARAMS[i]} - {2 * end} mm")
                        box.setExpression(pos, f"{end} mm")
                else:
                    far = index & 1
                    index >>= 1
                    start = f"Master.{PARAMS[i]} - {side} mm" if far else "0 mm"
                    for box, gap in ((outer, 0), (bore, wall)):
                        setattr(box, size, side - 2 * gap)
                        box.setExpression(pos, f"{start} + {gap} mm")
            member = doc.addObject("Part::Cut", name)
            member.Base, member.Tool = outer, bore
            outer.Visibility = bore.Visibility = False
            member.addProperty("App::PropertyString", "RequirementId")
            member.RequirementId = row["requirement_id"]
    doc.recompute()


def verify(doc, frame):
    doc.recompute()
    if any("Invalid" in obj.State for obj in doc.Objects):
        raise ValueError("Invalid recompute")
    side, wall = frame["section_mm"], frame["wall_mm"]
    dims = [frame["requirements"][name.lower()]["target_mm"] for name in SIZES]
    area = side**2 - (side - 2 * wall) ** 2
    shapes = []
    observed = {}
    for axis, row in enumerate(frame["cuts"]):
        origins = list(
            itertools.product(
                *[
                    (0 if i == 2 else side,) if i == axis else (0, d - side)
                    for i, d in enumerate(dims)
                ]
            )
        )
        for name in row["objects"]:
            obj = doc.getObject(name)
            shape = obj.Shape
            if (
                obj.RequirementId != row["requirement_id"]
                or not shape.isValid()
                or len(shape.Solids) != 1
            ):
                raise ValueError(f"Invalid member {name}")
            bounds = shape.BoundBox
            sizes = [bounds.XLength, bounds.YLength, bounds.ZLength]
            start = [bounds.XMin, bounds.YMin, bounds.ZMin]
            origin = next((p for p in origins if math.dist(p, start) < 1e-6), None)
            expected = [side] * 3
            expected[axis] = row["length_mm"]
            if origin is None or math.dist(sizes, expected) > 1e-6:
                raise ValueError(f"Incorrect placement or size {name}")
            origins.remove(origin)
            if not math.isclose(shape.Volume, area * row["length_mm"], abs_tol=1e-5):
                raise ValueError(f"Incorrect volume {name}")
            observed[name] = {"start_mm": start, "size_mm": sizes, "volume_mm3": shape.Volume}
            shapes.append(shape)
    if len(shapes) != 12:
        raise ValueError("Missing members")
    for a, b in itertools.combinations(shapes, 2):
        if a.common(b).Volume > 1e-6:
            raise ValueError("Interference detected")
    return {
        "passed": True,
        "freecad": ".".join(App.Version()[:3]),
        "objects": observed,
        "pairwise_interference_checks": 66,
    }


def execute():
    output = Path(os.environ["FRAME_PILOT_OUTPUT"])
    frame = json.loads((output / "plan.json").read_text())
    path = str(output / "frame.FCStd")
    doc = App.newDocument("DemoFrame")
    try:
        build(doc, frame)
        doc.saveAs(path)
    finally:
        App.closeDocument(doc.Name)
    saved = App.openDocument(path)
    try:
        report = verify(saved, frame)
        # Drive all three expressions after reload, then discard the probe.
        probe = copy.deepcopy(frame)
        for key, row in zip(PARAMS, probe["cuts"], strict=True):
            requirement = probe["requirements"][row["axis"]]
            current = requirement["target_mm"]
            if getattr(saved.Master, key).Value != current:
                raise ValueError(f"Incorrect master parameter {key}")
            delta = 1 if current < requirement["max_mm"] else -1
            requirement["target_mm"] += delta
            row["length_mm"] += delta
            setattr(saved.Master, key, current + delta)
        verify(saved, probe)
        report["parameter_probe_passed"] = True
    finally:
        App.closeDocument(saved.Name)
    with (output / "inspection.json").open("x") as stream:
        json.dump(report, stream, indent=2, allow_nan=False)


if os.environ.get("FRAME_PILOT_OUTPUT") and not App.listDocuments():
    try:
        execute()
    except Exception:
        traceback.print_exc()
    QtCore.QTimer.singleShot(0, Gui.getMainWindow().close)
