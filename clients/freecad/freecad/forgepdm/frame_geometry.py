"""Conservative finished-solid congruence. CAD imports stay on the GUI thread.

Serialized geometry hashes remain exact evidence; these comparisons never create
an approximate identity hash. All returned transforms map reference local space
to candidate local space and contain only proper rotation and translation.
"""

import hashlib
import itertools
import math
from zipfile import ZipFile
from xml.etree import ElementTree as ET

TOLERANCE_MM = 0.000001
LENGTH_TOLERANCE_MM = 0.001
ALGORITHM = "rigid-solid-v1"
IDENTITY = [1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0]


def local_shape(document, row):
    feature = document.getObject(row["feature_name"])
    shape = feature.Shape.copy()
    shape.Placement = feature.Placement.inverse().multiply(shape.Placement)
    return shape


def snapshot_shape(path):
    """Read only the verified standalone member BREP, without opening documents."""
    import Part

    with ZipFile(path) as archive:
        xml = archive.read("Document.xml")
        if b"<!DOCTYPE" in xml.upper() or b"<!ENTITY" in xml.upper():
            raise ValueError("Unsupported member XML")
        root = ET.fromstring(xml)
        prop = root.find(
            "./ObjectData/Object[@name='Member']/Properties/Property[@name='Shape']/Part"
        )
        if prop is None:
            raise ValueError("Published member has no standalone shape")
        name = prop.get("file")
        if archive.getinfo(name).file_size > 256 * 1024**2:
            raise ValueError("Published member geometry exceeds comparison limits")
        shape = Part.Shape()
        shape.importBrepFromString(archive.read(name).decode())
        return shape


def exact_hash(shape):
    return hashlib.sha256(shape.exportBrepToString().encode()).hexdigest()


def topology(shape):
    return [
        len(getattr(shape, key))
        for key in ("Solids", "Shells", "Faces", "Wires", "Edges", "Vertexes")
    ]


def volume_tolerance(shape):
    # Boolean arithmetic loses precision at large dimensions. The linear gate
    # below is independent of this scale-aware numerical volume allowance.
    return max(1e-9, abs(shape.Volume) * 1e-9)


def _inertia(shape):
    if len(shape.Solids) != 1:
        raise ValueError("Automatic comparison supports single finished solids")
    return shape.Solids[0].PrincipalProperties


def signature(shape):
    shape = shape.Solids[0] if len(shape.Solids) == 1 else shape
    if shape.isNull() or not shape.isValid() or not shape.Solids:
        return None
    if any(
        type(face.Surface).__name__
        not in {"Plane", "Cylinder", "Cone", "Sphere", "Toroid", "Torus"}
        for face in shape.Faces
    ):
        return None
    return dict(
        topology=topology(shape),
        volume=shape.Volume,
        area=shape.Area,
        radii=sorted(_inertia(shape)["RadiusOfGyration"]),
    )


def candidates(a, b):
    if not a or not b or a["topology"] != b["topology"]:
        return False
    return (
        math.isclose(a["volume"], b["volume"], rel_tol=1e-8, abs_tol=1e-8)
        and math.isclose(a["area"], b["area"], rel_tol=1e-8, abs_tol=1e-6)
        and all(
            math.isclose(x, y, rel_tol=1e-8, abs_tol=TOLERANCE_MM)
            for x, y in zip(a["radii"], b["radii"])
        )
    )


def bucket(row, material):
    # Dimensions, volume and moments are checked inside a section/material bin.
    # Do not round a dimensional quantity into an equivalence decision.
    import json

    return row["family"], row["size"], json.dumps(material, sort_keys=True)


def _axes(shape):
    import FreeCAD as App

    principal = _inertia(shape)
    axes = [
        principal[key]
        for key in ("FirstAxisOfInertia", "SecondAxisOfInertia", "ThirdAxisOfInertia")
    ]
    # Face/section axes also cover repeated inertia moments and round profiles.
    for face in shape.Faces:
        surface = face.Surface
        if type(surface).__name__ in ("Plane", "Cylinder", "Cone", "Torus"):
            axis = surface.Axis
            axes.append(axis)
            radial = face.CenterOfMass - shape.CenterOfMass
            if radial.Length > TOLERANCE_MM:
                axes.append(radial)
    for edge in shape.Edges:
        if type(edge.Curve).__name__ in ("Line", "LineSegment"):
            axes.append(edge.tangentAt(edge.FirstParameter))
    result = []
    for value in axes:
        axis = App.Vector(value)
        if axis.Length < 1e-12:
            continue
        axis.normalize()
        if not any(abs(axis.dot(old)) > 1 - 1e-10 for old in result):
            result.append(axis)
        if len(result) > 24:
            return []  # Unbounded/unsupported symmetry remains separate.
    return result


def _frames(shape, axes=None):
    import FreeCAD as App

    axes = _axes(shape) if axes is None else axes
    result = []
    for x, other in itertools.permutations(axes, 2):
        y = other - x * other.dot(x)
        if y.Length < 1e-8:
            continue
        y.normalize()
        z = x.cross(y)
        for sx, sy in ((1, 1), (-1, 1), (1, -1), (-1, -1)):
            matrix = App.Matrix()
            for col, vector in enumerate((x * sx, y * sy, z * sx * sy)):
                for row, value in enumerate((vector.x, vector.y, vector.z)):
                    setattr(matrix, "A{}{}".format(row + 1, col + 1), value)
            result.append(App.Placement(matrix).Rotation)
    return result


def _surface_check(a, b):
    """Reject boundary offsets independently of volume cancellation."""
    import Part

    boundary = Part.makeCompound(b.Faces)
    points = [v.Point for v in a.Vertexes]
    for edge in a.Edges:
        lo, hi = edge.ParameterRange
        points.extend(edge.valueAt(lo + (hi - lo) * t) for t in (0.25, 0.5, 0.75))
    for face in a.Faces:
        lo, hi, bottom, top = face.ParameterRange
        for u, v in ((0.25, 0.25), (0.5, 0.5), (0.75, 0.75)):
            point = face.valueAt(lo + (hi - lo) * u, bottom + (top - bottom) * v)
            if face.isInside(point, TOLERANCE_MM, True):
                points.append(point)
    return all(Part.Vertex(point).distToShape(boundary)[0] <= TOLERANCE_MM for point in points)


def verify(reference, candidate, matrix):
    import FreeCAD as App

    reference, candidate = reference.Solids[0], candidate.Solids[0]
    transformed = reference.copy()
    transformed.Placement = App.Placement(App.Matrix(*matrix)).multiply(transformed.Placement)
    if topology(transformed) != topology(candidate):
        return None
    a, b = transformed.optimalBoundingBox(False, False), candidate.optimalBoundingBox(False, False)
    if any(
        abs(getattr(a, k) - getattr(b, k)) > TOLERANCE_MM
        for k in ("XMin", "YMin", "ZMin", "XMax", "YMax", "ZMax")
    ):
        return None
    # No fuzzy Boolean tolerance: uncertainty or an OCC error is a non-match.
    forward = transformed.cut(candidate)
    reverse = candidate.cut(transformed)
    volumes = [abs(forward.Volume), abs(reverse.Volume)]
    limit = min(volume_tolerance(reference), volume_tolerance(candidate))
    if max(volumes) > limit:
        return None
    # A small residual volume may still be intentional machining on a large
    # part. Test its own boundaries as well, rather than sampling only the source.
    if forward.Solids and not _surface_check(forward, candidate):
        return None
    if reverse.Solids and not _surface_check(reverse, transformed):
        return None
    if not _surface_check(transformed, candidate) or not _surface_check(candidate, transformed):
        return None
    return dict(
        algorithm=ALGORITHM,
        tolerance_mm=TOLERANCE_MM,
        topology=topology(reference),
        difference_volumes_mm3=volumes,
        volume_tolerance_mm3=limit,
        boundary_verified=True,
    )


def align(reference, candidate):
    """A deterministic verified rigid alignment, or None for any uncertainty.

    Equivalent symmetry transforms are safe: every returned transform is tested
    against the entire finished solid. A missing or failed alignment is not proof.
    """
    import FreeCAD as App

    try:
        if len(reference.Solids) != 1 or len(candidate.Solids) != 1:
            return None
        reference, candidate = reference.Solids[0], candidate.Solids[0]
        if not candidates(signature(reference), signature(candidate)):
            return None
        # Try a translated identity first (common for links and upright copies).
        rotations = [App.Rotation()]
        properties = [_inertia(s) for s in (reference, candidate)]
        distinct = all(
            min(abs(a - b) for a, b in itertools.combinations(p["Moments"], 2))
            > max(abs(m) for m in p["Moments"]) * 1e-7
            for p in properties
        )
        axes = [
            [p[k] for k in ("FirstAxisOfInertia", "SecondAxisOfInertia", "ThirdAxisOfInertia")]
            if distinct
            else None
            for p in properties
        ]
        ra, rb = _frames(reference, axes[0]), _frames(candidate, axes[1])
        # The first frame includes principal axes; signed/permuted alternatives
        # of the candidate cover all distinct-inertia orientations efficiently.
        if ra:
            rotations.extend(r.multiply(ra[0].inverted()) for r in rb)
        if rb:
            rotations.extend(rb[0].multiply(r.inverted()) for r in ra)
        # Repeated inertia moments can choose arbitrary bases on BOTH solids.
        # Pair analytic face/section bases as well; cap search conservatively.
        if not distinct:
            rotations = itertools.chain(
                rotations,
                (
                    b.multiply(a.inverted())
                    for a, b in itertools.islice(itertools.product(ra, rb), 8192)
                ),
            )
        seen = set()
        for rotation in rotations:
            translation = candidate.CenterOfMass - rotation.multVec(reference.CenterOfMass)
            matrix = list(App.Placement(translation, rotation).toMatrix().A)
            key = tuple(round(v, 10) for v in matrix)
            if key in seen:
                continue
            seen.add(key)
            evidence = verify(reference, candidate, matrix)
            if evidence:
                return matrix, evidence
    except Exception:
        return None
    return None


def equivalent_rows(reference_row, candidate_row):
    return (
        reference_row["family"] == candidate_row["family"]
        and reference_row["size"] == candidate_row["size"]
        and abs(reference_row["finished_length_mm"] - candidate_row["finished_length_mm"])
        <= LENGTH_TOLERANCE_MM
    )


def compose(left, right):
    return [
        sum(left[r * 4 + k] * right[k * 4 + c] for k in range(4))
        for r in range(4)
        for c in range(4)
    ]
