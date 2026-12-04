"""FrameForge 0.2.1 feature resolution, persistent identity and member staging.

Independently implemented from the documented upstream property interface.
FrameForge code is neither bundled nor imported during addon startup.
"""

import math
import hashlib

from .workspace import WorkspaceError

VERSION = "0.2.1"
FEATURES = {
    ("freecad.frameforge.profile", "Profile"): "profile",
    ("freecad.frameforge.trimmed_profile", "TrimmedProfile"): "trim",
    ("freecad.frameforge.extruded_cutout", "ExtrudedCutout"): "cutout",
    ("freecad.frameforge.parametric_line", "ParametricLine"): "construction",
}


def kind(obj):
    proxy = type(getattr(obj, "Proxy", None))
    value = FEATURES.get((proxy.__module__, proxy.__name__))
    if value is None and proxy.__module__.startswith("freecad.frameforge."):
        raise WorkspaceError("Unsupported FrameForge feature: " + obj.Name)
    if value is not None and obj.TypeId != "Part::FeaturePython":
        raise WorkspaceError("Unexpected FrameForge feature type: " + obj.Name)
    return value


def _number(value, name, *, positive=False):
    value = float(getattr(value, "Value", value))
    if not math.isfinite(value) or value < 0 or (positive and value == 0):
        raise WorkspaceError("Invalid FrameForge " + name)
    return value


def _base(obj):
    feature = kind(obj)
    if feature == "trim":
        return obj.TrimmedBody
    if feature == "cutout":
        value = obj.baseObject
        if not isinstance(value, tuple) or len(value) != 2:
            raise WorkspaceError("Invalid FrameForge cutout base: " + obj.Name)
        return value[0]
    return None


def geometry_hash(obj):
    shape = getattr(obj, "Shape", None)
    if shape is None or not hasattr(shape, "exportBrepToString"):
        return None
    shape = shape.copy()
    shape.Placement = obj.Placement.inverse().multiply(shape.Placement)
    return hashlib.sha256(shape.exportBrepToString().encode()).hexdigest()


def occurrence_placement(obj):
    """Global placement also for App::Link runtimes without getGlobalPlacement."""
    if hasattr(obj, "getGlobalPlacement"):
        return obj.getGlobalPlacement()
    parent = obj.getParentGeoFeatureGroup() if hasattr(obj, "getParentGeoFeatureGroup") else None
    return occurrence_placement(parent).multiply(obj.Placement) if parent else obj.Placement


def _local_links(document, obj):
    """Yield declared object links, rejecting implicit external dependencies."""
    for name in getattr(obj, "PropertiesList", ()):
        if "Link" not in obj.getTypeIdOfProperty(name):
            continue
        pending = [getattr(obj, name)]
        while pending:
            value = pending.pop()
            if isinstance(value, (tuple, list)):
                pending.extend(value)
            elif hasattr(value, "Document"):
                if value.Document is not document:
                    raise WorkspaceError(
                        "External FrameForge dependency {}.{} requires a managed whole-object link".format(
                            obj.Name, name
                        )
                    )
                yield name, value


def _authoring_helpers(document, roots):
    """Follow native face sources and sketch attachments, never arbitrary solids."""
    supported = {
        "Part::Face": {"Sources"},
        "Sketcher::SketchObject": {"AttachmentSupport", "Support"},
    }
    complete, active = set(), set()
    pending = [(obj, False) for obj in roots]
    while pending:
        obj, leaving = pending.pop()
        if leaving:
            active.remove(obj.Name)
            complete.add(obj.Name)
            continue
        if obj.TypeId not in supported or obj.Name in complete:
            continue
        if obj.Name in active:
            raise WorkspaceError("FrameForge authoring dependency cycle: " + obj.Name)
        if getattr(obj, "Proxy", None) is not None:
            helper = "sketch" if obj.TypeId == "Sketcher::SketchObject" else "face"
            raise WorkspaceError(
                "Custom FrameForge {} proxies require a dedicated adapter: {}".format(
                    helper, obj.Name
                )
            )
        active.add(obj.Name)
        pending.append((obj, True))
        # Inspect every declared link for external references, while following
        # only the native properties that establish consumed authoring geometry.
        for name, target in _local_links(document, obj):
            if name in supported[obj.TypeId]:
                pending.append((target, False))
    return complete


def inspect(document):
    """Return final physical occurrences, separately from their authoring closure.

    No IDs are assigned and no features recomputed or saved. Visibility and PID
    are presentation facts, never membership or identity keys.
    """
    for obj in document.Objects:
        recognized = kind(obj)
        if (
            obj.TypeId == "Part::FeaturePython"
            and (hasattr(obj, "FrameforgeVersion") or hasattr(obj, IDENTITY))
            and not recognized
        ):
            raise WorkspaceError(
                "FrameForge 0.2.1 must be installed and its feature proxies restored before this model can be managed"
            )
    features = {obj.Name: obj for obj in document.Objects if kind(obj)}
    if not features:
        return {"format": 1, "adapter": VERSION, "members": [], "authoring": []}
    helper_roots = []
    for obj in features.values():
        feature = kind(obj)
        if feature != "construction" and getattr(obj, "FrameforgeVersion", None) != VERSION:
            raise WorkspaceError(
                "FrameForge {} is required for '{}'; preserve the original and migrate a separate copy before synchronization".format(
                    VERSION, obj.Name
                )
            )
        if any(state in ("Invalid", "Error") for state in getattr(obj, "State", ())):
            raise WorkspaceError("FrameForge object has a geometry error: " + obj.Name)
        # Local modeling dependencies are retained. Arbitrary external subelement
        # references must not become implicit, unpinned PDM dependencies.
        helper_roots.extend(target for _, target in _local_links(document, obj))
    authoring_helpers = _authoring_helpers(document, helper_roots)
    consumed = set()
    roots = {}
    for obj in features.values():
        if kind(obj) == "construction":
            continue
        current, seen = obj, set()
        while kind(current) in ("trim", "cutout"):
            if current.Name in seen:
                raise WorkspaceError("FrameForge authoring dependency cycle: " + obj.Name)
            seen.add(current.Name)
            current = _base(current)
            if current is None or current.Document is not document or current.Name not in features:
                raise WorkspaceError("Unresolved FrameForge base: " + obj.Name)
            consumed.add(current.Name)
        if kind(current) != "profile":
            raise WorkspaceError("FrameForge member does not resolve to a profile: " + obj.Name)
        roots[obj.Name] = current
    final = {
        name: obj
        for name, obj in features.items()
        if name not in consumed and kind(obj) != "construction"
    }
    occurrences = [(obj, obj) for obj in final.values()]
    for link in document.Objects:
        if link.TypeId != "App::Link":
            continue
        target = link.LinkedObject
        if (
            target is not None
            and getattr(target, "Document", None) is document
            and target.Name in features
        ):
            if getattr(link, "Scale", 1) != 1 or any(
                v != 1 for v in getattr(link, "ScaleVector", (1, 1, 1))
            ):
                raise WorkspaceError(
                    "Scaled or mirrored FrameForge links require independent finished geometry: "
                    + link.Name
                )
            if getattr(link, "ElementCount", 0):
                raise WorkspaceError(
                    "FrameForge link arrays require explicit expansion: " + link.Name
                )
            if target.Name not in final:
                raise WorkspaceError(
                    "Link to an intermediate FrameForge feature requires review: " + link.Name
                )
            occurrences.append((link, target))
    members = []
    for occurrence, obj in occurrences:
        shape = getattr(obj, "Shape", None)
        if shape is None or shape.isNull() or not shape.isValid() or not shape.Solids:
            raise WorkspaceError("FrameForge member has no valid solid: " + obj.Name)
        base = roots[obj.Name]
        # In FrameForge 0.2.x Length is the finished structural length;
        # ProfileLength belongs to the authoring profile and may differ.
        finished = _number(obj.Length, "finished length", positive=True)
        nominal = _number(base.ProfileLength, "nominal length", positive=True)
        estimate = getattr(obj, "ApproxWeight", None)
        members.append(
            {
                "object_name": occurrence.Name,
                "feature_name": obj.Name,
                "base_name": base.Name,
                "label": occurrence.Label,
                "pid": str(getattr(obj, "PID", "")),
                "family": str(obj.Family),
                "size": str(obj.SizeName),
                "material_text": str(obj.Material),
                "nominal_length_mm": nominal,
                "finished_length_mm": finished,
                "cut_angle_a": str(getattr(obj, "CuttingAngleA", "")) or None,
                "cut_angle_b": str(getattr(obj, "CuttingAngleB", "")) or None,
                "has_cutout": bool(getattr(obj, "Cutout", False)),
                "estimated_mass_kg": _number(estimate, "estimated mass")
                if estimate is not None
                else None,
                "finished_volume_mm3": _number(shape.Volume, "finished volume", positive=True),
                "geometry_hash": geometry_hash(obj),
                "placement": list(occurrence_placement(occurrence).toMatrix().A)
                if hasattr(occurrence, "Placement")
                else None,
                "visible": bool(
                    getattr(getattr(occurrence, "ViewObject", None), "Visibility", True)
                ),
            }
        )
    return {
        "format": 1,
        "adapter": VERSION,
        "members": sorted(members, key=lambda row: row["object_name"]),
        "authoring": sorted(
            set(features)
            | authoring_helpers
            | {
                obj.CustomProfile.Name
                for obj in features.values()
                if getattr(obj, "CustomProfile", None) is not None
                and obj.CustomProfile.Document is document
            }
        ),
    }


def stage_member(document, member, destination, source_hash, *, preview=False):
    """Create a disposable native geometric deliverable from an exact saved source.

    This stages geometry only. It does not register a P-item or claim publication.
    The caller must retain the source occurrence placement and attach provenance
    through the future atomic publication service.
    """
    from pathlib import Path

    import FreeCAD as App

    from . import cad, workspace

    destination = Path(destination)
    if destination.exists() or destination.is_symlink():
        raise WorkspaceError("Member staging destination already exists")
    if cad.document_modified(document) or not document.FileName:
        raise WorkspaceError("Save the frame master before staging member geometry")
    if workspace.digest(document.FileName)[0] != source_hash:
        raise WorkspaceError("Frame master saved bytes changed before member staging")
    current = {row["object_name"]: row for row in inspect(document)["members"]}
    if current.get(member["object_name"]) != member:
        raise WorkspaceError("FrameForge member changed after review")
    feature = document.getObject(member["feature_name"])
    shape = feature.Shape.copy()
    shape.Placement = feature.Placement.inverse().multiply(shape.Placement)
    active = App.ActiveDocument
    staged = None
    try:
        staged = App.newDocument("ForgePDMFrameMemberStage")
        obj = staged.addObject("Part::Feature", "Member")
        obj.Shape = shape
        obj.Label = member["label"]
        staged.recompute()
        staged.saveAs(str(destination))
        digest, size = workspace.digest(destination)
        if cad.document_modified(document) or workspace.digest(document.FileName)[0] != source_hash:
            raise WorkspaceError("Frame master changed during member staging")
        result = {
            "path": str(destination),
            "content_hash": digest,
            "byte_size": size,
            "source_content_hash": source_hash,
            "fabrication": member.copy(),
        }
        if preview:
            try:
                from . import model_preview
                import FreeCADGui as Gui

                # This disposable document was just saved; clear its GUI-only
                # dirty marker without altering any source/user document.
                if not staged.isTouched():
                    Gui.getDocument(staged.Name).Modified = False
                result["model_preview"] = model_preview.capture(staged)
            except Exception as error:
                result["model_preview_error"] = str(error)
                result["model_preview_warning"] = "Standalone member 3D preview generation failed."
        return result
    finally:
        if staged is not None:
            App.closeDocument(staged.Name)
        if active is not None and active.Name in App.listDocuments():
            App.setActiveDocument(active.Name)


IDENTITY = "PDMFrameIdentity"
MANIFEST = "PDMFrameManifest"


def identity(obj):
    import json
    from uuid import UUID

    raw = getattr(obj, IDENTITY, "")
    if not raw:
        return None
    try:
        value = json.loads(raw)
        if set(value) != {"format", "member_id", "occurrence_id"} or value["format"] != 1:
            raise ValueError()
        for field in ("member_id", "occurrence_id"):
            if str(UUID(value[field])) != value[field]:
                raise ValueError()
        return value
    except (ValueError, TypeError, KeyError) as error:
        raise WorkspaceError("Invalid FrameForge identity on " + obj.Name) from error


def identity_plan(document, report):
    """Propose persistent IDs, inheriting a member through additional machining."""
    from uuid import uuid4

    result, sources, occurrences = {}, {}, set()
    for member in report["members"]:
        obj = document.getObject(member["object_name"])
        feature = document.getObject(member["feature_name"])
        current, inherited = feature, None
        while current is not None:
            inherited = identity(current)
            if inherited:
                break
            current = _base(current)
        if feature.Name not in sources:
            sources[feature.Name] = (inherited or {}).get("member_id", str(uuid4()))
        saved = identity(obj)
        value = {
            "format": 1,
            "member_id": sources[feature.Name],
            "occurrence_id": (saved or (inherited if obj is feature else None) or {}).get(
                "occurrence_id", str(uuid4())
            ),
        }
        if saved and saved["member_id"] != value["member_id"]:
            raise WorkspaceError(
                "FrameForge occurrence changed its member; explicitly reconcile " + obj.Name
            )
        if value["occurrence_id"] in occurrences:
            raise WorkspaceError(
                "Copied FrameForge occurrence identity; explicitly clear PDMFrameIdentity on the intended new occurrence before review"
            )
        occurrences.add(value["occurrence_id"])
        result[obj.Name] = value
    # Independent features cannot silently share copied member identities.
    if len(set(sources.values())) != len(sources):
        import json

        metadata = document.getObject("ForgePDM_Metadata")
        groups = json.loads(getattr(metadata, "PDMFrameGroups", "{}"))
        for mid in set(sources.values()):
            names = {name for name, value in sources.items() if value == mid}
            modern = any(
                m["member_id"] == mid and m.get("grouping")
                for m in (manifest(document) or {}).get("members", [])
            )
            if len(names) > 1 and not modern:
                rows = [row for row in report["members"] if row["feature_name"] in names]
                keys = (
                    "geometry_hash",
                    "family",
                    "size",
                    "finished_length_mm",
                    "cut_angle_a",
                    "cut_angle_b",
                    "has_cutout",
                    "finished_volume_mm3",
                )
                if not rows[0].get("geometry_hash") or any(
                    any(row.get(key) != rows[0].get(key) for key in keys) for row in rows[1:]
                ):
                    raise WorkspaceError(
                        "Grouped FrameForge members now have different geometry; select the changed members and synchronize to assign independent identities"
                    )
            if len(names) > 1 and not modern and not names.issubset(set(groups.get(mid, []))):
                raise WorkspaceError(
                    "Independent FrameForge features share copied identities; explicitly reconcile them before publication"
                )
    return result


def apply_identities(document, plan):
    """Caller must have verified current master lifecycle, access and checkout."""
    import json

    for name, value in plan.items():
        obj = document.getObject(name)
        if obj is None:
            raise WorkspaceError("FrameForge occurrence disappeared during review")
        if IDENTITY not in obj.PropertiesList:
            obj.addProperty("App::PropertyString", IDENTITY, "ForgePDM")
        elif obj.getTypeIdOfProperty(IDENTITY) != "App::PropertyString":
            raise WorkspaceError("Incompatible FrameForge identity property")
        setattr(obj, IDENTITY, json.dumps(value, sort_keys=True))


def manifest(document):
    import json

    metadata = document.getObject("ForgePDM_Metadata")
    raw = getattr(metadata, MANIFEST, "") if metadata else ""
    from . import workspace

    try:
        bound = workspace.binding(
            document.FileName, getattr(metadata, "ServerUrl", ""), require_uploaded=False
        )
        recorded = bound["entry"].get("frame_members")
        if recorded:
            if recorded.get("revision_id") != getattr(metadata, "RevisionId", None):
                raise WorkspaceError("Frame member ledger belongs to another revision")
            return recorded
    except (OSError, ValueError, AttributeError):
        pass
    except workspace.WorkspaceError:
        if not raw:
            return None
    if not raw:
        return None
    value = json.loads(raw)
    if (
        value.get("format") not in (1, 2)
        or value.get("adapter") != VERSION
        or value.get("revision_id") != metadata.RevisionId
    ):
        raise WorkspaceError("Unsupported FrameForge member manifest")
    return value


def restore_manifest(document, value):
    import json

    metadata = document.getObject("ForgePDM_Metadata")
    if metadata is None or value.get("revision_id") != metadata.RevisionId:
        raise WorkspaceError("FrameForge manifest identifies a different master")
    if MANIFEST not in metadata.PropertiesList:
        metadata.addProperty("App::PropertyString", MANIFEST, "ForgePDM")
    setattr(metadata, MANIFEST, json.dumps(value, sort_keys=True))


def occurrence(document, obj):
    saved = identity(obj)
    value = manifest(document)
    if not saved or not value:
        return None
    for member in value["members"]:
        if member["member_id"] == saved["member_id"] and any(
            o["occurrence_id"] == saved["occurrence_id"] and o["object_name"] == obj.Name
            for o in member["occurrences"]
        ):
            return member
    return None


def mapped_occurrences(document, value=None):
    """Resolve published members by object and persistent identity, never label."""
    result = {}
    for member in (value or manifest(document) or {}).get("members", []):
        for occurrence in member["occurrences"]:
            obj = document.getObject(occurrence["object_name"])
            saved = identity(obj) if obj is not None else None
            if saved and (
                saved["member_id"] == member["member_id"]
                and saved["occurrence_id"] == occurrence["occurrence_id"]
            ):
                result[obj.Name] = member
    return result


def capture_bom(document, *, allow_incomplete=False):
    report = inspect(document)
    if not report["members"]:
        return [], set()
    saved = manifest(document)
    if not saved and allow_incomplete:
        return [], set(report["authoring"]) | {row["object_name"] for row in report["members"]}
    if not saved:
        raise WorkspaceError("Synchronize FrameForge Members before reviewing the engineering BOM")
    result = []
    for row in report["members"]:
        obj = document.getObject(row["object_name"])
        member = occurrence(document, obj)
        if member is None and allow_incomplete:
            continue
        if member is None:
            raise WorkspaceError("FrameForge membership changed; synchronize members again")
        # The manifest's occurrence-specific fabrication snapshot is retained.
        occurrence_row = next(
            o for o in member["occurrences"] if o["occurrence_id"] == identity(obj)["occurrence_id"]
        )
        original = occurrence_row.get("fabrication", member["fabrication"])
        for key in (
            "family",
            "size",
            "material_text",
            "nominal_length_mm",
            "finished_length_mm",
            "cut_angle_a",
            "cut_angle_b",
            "has_cutout",
            "finished_volume_mm3",
            "geometry_hash",
        ):
            if not allow_incomplete and row.get(key) != original.get(key):
                raise WorkspaceError("FrameForge geometry changed; synchronize members again")
        result.append(
            dict(
                object_name=obj.Name,
                property_name="PDMFrameIdentity",
                occurrence_id=identity(obj)["occurrence_id"],
                target_revision_id=member["target_revision_id"],
                target_dataset_id=member["target_dataset_id"],
                target_file_id=member["target_file_id"],
                component_label=member["description"],
            )
        )
    ignored = set(report["authoring"]) | {row["object_name"] for row in report["members"]}
    return result, ignored
