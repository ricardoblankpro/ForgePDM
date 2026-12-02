"""Native solid comparison acceptance; creates no documents or server records."""


def run(App, Gui, directory):
    import json
    import time
    from pathlib import Path
    from unittest.mock import patch
    import Part
    from freecad.forgepdm import frame_geometry as geo

    case = Path(directory)
    assert case.name.startswith("forgepdm-frame-")
    transform = App.Placement(App.Vector(230, -71, 540), App.Rotation(App.Vector(1, 3, 7), 73))
    box = Part.makeBox(40, 60, 500)
    square = Part.makeBox(40, 40, 500).cut(Part.makeBox(36, 36, 502, App.Vector(2, 2, -1)))
    tube = Part.makeCylinder(25, 500).cut(Part.makeCylinder(21, 500))
    machined = box.cut(Part.makeCylinder(4, 80, App.Vector(9, -10, 70), App.Vector(0, 1, 0))).cut(
        Part.makeBox(7, 9, 20, App.Vector(0, 0, 210))
    )
    # An oblique half-space produces an actual end miter.
    cutter = Part.makeBox(100, 100, 150, App.Vector(-30, -20, 450))
    cutter.rotate(App.Vector(20, 20, 450), App.Vector(0, 1, 0), 35)
    miter = square.cut(cutter)
    checks = []
    for name, shape in [
        ("rotated_translated", box),
        ("symmetric_square", square),
        ("round_tube", tube),
        ("holes_and_cutout", machined),
        ("miter", miter),
    ]:
        candidate = shape.copy()
        candidate.Placement = transform
        started = time.monotonic()
        result = geo.align(shape, candidate)
        assert result, name
        assert max(result[1]["difference_volumes_mm3"]) <= result[1]["volume_tolerance_mm3"]
        checks.append(dict(name=name, seconds=time.monotonic() - started))
    reversed_shape = machined.copy()
    reversed_shape.Placement = App.Placement(
        App.Vector(0, 0, 500), App.Rotation(App.Vector(1, 0, 0), 180)
    )
    assert geo.align(machined, reversed_shape)
    checks.append(dict(name="reversed_ends"))

    # Same length and mass, different machining: independently sized holes break
    # end/section symmetries so moving only one hole cannot be a rigid transform.
    def holes(z):
        return box.cut(Part.makeCylinder(4, 80, App.Vector(9, -10, z), App.Vector(0, 1, 0))).cut(
            Part.makeCylinder(6, 80, App.Vector(29, -10, 370), App.Vector(0, 1, 0))
        )

    assert geo.align(holes(70), holes(90)) is None
    assert geo.align(box, Part.makeBox(40, 60, 500.000005)) is None
    checks.extend(
        [
            dict(name="equal_length_mass_different_machining_rejected"),
            dict(name="five_nanometre_length_change_rejected"),
        ]
    )
    handed = machined.cut(Part.makeCylinder(6, 60, App.Vector(-10, 43, 370), App.Vector(1, 0, 0)))
    reflected = handed.mirror(App.Vector(0, 0, 0), App.Vector(1, 0, 0))
    assert geo.align(handed, reflected) is None
    assert geo.align(box, Part.Shape()) is None
    with patch.object(geo, "verify", side_effect=RuntimeError("Disposable Boolean failure")):
        assert geo.align(box, box.copy()) is None
    checks.extend(
        [
            dict(name="reflection_only_match_rejected"),
            dict(name="invalid_solid_rejected"),
            dict(name="boolean_failure_remains_separate"),
        ]
    )
    row = dict(family="Tube", size="50x4", finished_length_mm=500.0)
    assert geo.equivalent_rows(row, dict(row, finished_length_mm=500.000999))
    assert not geo.equivalent_rows(row, dict(row, finished_length_mm=500.001001))
    # Candidate filtering excludes 999 clearly different lengths before alignment.
    started = time.monotonic()
    signature = geo.signature(box)
    candidates = sum(
        geo.candidates(signature, geo.signature(Part.makeBox(40, 60, 500 + i))) for i in range(1000)
    )
    assert candidates == 1
    checks.append(
        dict(
            name="1000_member_candidate_filter",
            seconds=time.monotonic() - started,
            alignment_candidates=candidates,
        )
    )
    (case / "native-congruence-report.json").write_text(
        json.dumps(dict(checks=checks, tolerance_mm=geo.TOLERANCE_MM), indent=2)
    )
