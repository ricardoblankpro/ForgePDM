"""Capture automatic BOM evidence without modifying CAD or guessing exclusions."""

import hashlib
import json
from uuid import uuid4

from . import cad, settings, workspace
from .jobs import Request


ARRAY_ID = "ForgePDMBOMArrayId"


def assign_array_ids(document):
    arrays = [obj for obj in document.Objects if obj.TypeId == cad.LINEAR_LINK_ARRAY]
    if not arrays:
        return
    metadata = document.getObject("ForgePDM_Metadata")
    registry_name = "ForgePDMBOMArrayRegistry"
    registry = json.loads(getattr(metadata, registry_name, "") or "{}")
    by_identity = {}
    for array in arrays:
        identity = getattr(array, ARRAY_ID, "")
        by_identity.setdefault(identity, []).append(array)
    for identity, copies in by_identity.items():
        owner = registry.get(identity)
        for array in copies:
            if identity and (len(copies) == 1 or array.Name == owner):
                registry[identity] = array.Name
                continue
            if ARRAY_ID not in array.PropertiesList:
                array.addProperty("App::PropertyString", ARRAY_ID, "ForgePDM")
            new_id = str(uuid4())
            setattr(array, ARRAY_ID, new_id)
            array.setEditorMode(ARRAY_ID, 1)
            registry[new_id] = array.Name
    encoded = json.dumps(registry, sort_keys=True)
    if registry_name not in metadata.PropertiesList:
        metadata.addProperty("App::PropertyString", registry_name, "ForgePDM")
        metadata.setEditorMode(registry_name, 1)
    if getattr(metadata, registry_name) != encoded:
        setattr(metadata, registry_name, encoded)


def _array_keys(document, names):
    result = {}
    for name in names:
        array_name, number = name[:-1].rsplit("[", 1)
        array = document.getObject(array_name)
        identity = getattr(array, ARRAY_ID, "")
        if not identity:
            result[name] = "untracked:" + name
            continue
        placements = (
            [element.Placement for element in array.ElementList]
            if array.ShowElement
            else array.PlacementList
        )
        layout = hashlib.sha256(
            repr((array.Occurrences, array.Occurrences2, [str(p) for p in placements])).encode()
        ).hexdigest()
        row, column = divmod(int(number) - 1, array.Occurrences2)
        result[name] = f"array:{identity}:{layout}:{row}:{column}"
    return result


def capture(document, frame_members=None):
    references = cad.capture_bom(
        document,
        include_linear_arrays=True,
        **({"publication_frame": frame_members} if frame_members is not None else {}),
    )
    for ref in references:
        name = ref["object_name"]
        occurrence_id = ref.get("occurrence_id")
        if ref["property_name"] == "LinkedObject":
            occurrence_id = getattr(document.getObject(name), "ForgePDMOccurrenceId", "")
        ref["policy_key"] = (
            ref["property_name"] + ":" + occurrence_id if occurrence_id else "untracked:" + name
        )
        if ref.get("array_occurrences"):
            ref["array_keys"] = _array_keys(document, ref["array_occurrences"])
    return references


def _bind(client, path, source_hash, references, policy_version):
    pin_fields = ("target_revision_id", "target_dataset_id", "target_file_id", "target_object_name")
    if workspace.digest(path, client._checkpoint)[0] != source_hash:
        return {"policy_version": policy_version, "issue": "CAD changed while capturing the BOM"}
    direct = [r for r in references if r["property_name"] == "LinkedObject"]
    result = []
    try:
        bound = workspace.bind_references(client, direct)
    except workspace.WorkspaceError:
        return {
            "policy_version": policy_version,
            "issue": "A component could not be verified against its published pin",
        }
    for ref, target in zip(direct, bound):
        pin = [target[field] for field in pin_fields]
        result.append(
            dict(key=ref["policy_key"], object_name=ref["object_name"], kind="link", pin=pin)
        )
        result.extend(
            dict(key=key, object_name=ref["object_name"], kind="array", pin=pin)
            for key in ref.get("array_keys", {}).values()
        )
    for ref in references:
        if ref["property_name"] != "LinkedObject":
            result.append(
                dict(
                    key=ref["policy_key"],
                    object_name=ref["object_name"],
                    kind="frame" if ref["property_name"] == "PDMFrameIdentity" else "fastener",
                    occurrence_id=ref["occurrence_id"],
                )
            )
    return {"policy_version": policy_version, "occurrences": result}


def initialize(commands, client, document):
    if not settings.automatic_bom_default():
        return
    metadata = document.getObject("ForgePDM_Metadata")
    if not metadata.ItemNumber.startswith("A"):
        return
    policy = yield Request(
        "Checking automatic BOM support…", client.automatic_bom, (metadata.RevisionId,)
    )
    if policy is None:
        commands.warning(
            "ForgePDM",
            "This server does not support automatic BOM updates. CAD will still publish.",
        )
        return
    if not policy["version"]:
        yield Request(
            "Enabling automatic BOM for the new assembly…",
            client.configure_automatic_bom,
            (metadata.RevisionId, {"enabled": True, "version": 0, "initialize": True}),
            mutates=True,
        )


def prepare(client, document, frame_members=None):
    metadata = document.getObject("ForgePDM_Metadata")
    if not getattr(metadata, "ItemNumber", "").startswith("A"):
        return None
    read_policy = getattr(client, "automatic_bom", None)
    if read_policy is None:
        return None
    policy = yield Request("Checking the assembly BOM policy…", read_policy, (metadata.RevisionId,))
    if not policy or not policy["enabled"]:
        return None
    path = document.FileName
    source_hash = workspace.digest(path)[0]
    try:
        if cad.document_modified(document):
            raise workspace.WorkspaceError("CAD changed after saving; review the BOM")
        references = capture(document, frame_members)
    except workspace.WorkspaceError as error:
        return {
            "policy_version": policy["version"],
            "issue": str(error)[:400],
            "source_hash": source_hash,
        }
    result = yield Request(
        "Freezing automatic BOM occurrences…",
        _bind,
        (client, path, source_hash, references, policy["version"]),
    )
    return dict(result, source_hash=source_hash)


def for_snapshot(candidate, content_hash):
    if candidate is None:
        return None
    if candidate["source_hash"] != content_hash:
        return {
            "policy_version": candidate["policy_version"],
            "issue": "The published CAD differs from the captured BOM",
        }
    return {key: value for key, value in candidate.items() if key != "source_hash"}


def message(result):
    status = (result or {}).get("status")
    if status == "needs_review":
        return "BOM needs review: " + result["reason"]
    if status == "updated":
        return "BOM updated."
    if status == "current":
        return "BOM already current."
    return ""
