"""Preview and atomically duplicate a published native assembly and selected leaf parts."""

import hashlib
import json
from datetime import UTC, datetime
from uuid import uuid4

from forgepdm.application import native_baseline
from forgepdm.application.descriptions import DescriptionService
from forgepdm.application.manifests import REFERENCE_FIELDS
from forgepdm.application.materials import MaterialService
from forgepdm.domain.entities import Conflict, ItemKind
from forgepdm.infrastructure.storage import StorageError


def _source(c, authorization, user, rid):
    authorization.require_read_revision(user, rid, c)
    row = c.execute(
        "SELECT r.id AS revision_id,r.label AS revision,i.name,i.number,i.source_language,"
        "i.number_series,pi.project_id,p.archived FROM item_revisions r JOIN items i ON i.id=r.item_id "
        "LEFT JOIN project_items pi ON pi.item_id=i.id LEFT JOIN projects p ON p.id=pi.project_id "
        "WHERE r.id=? ORDER BY pi.project_id",
        (rid,),
    ).fetchall()
    return dict(row[0], single_project=len(row) == 1)


def _plan(c, manifests, user, rid, name, selected):
    auth = manifests.authorization
    auth.require_manage_revision(user, rid, c)
    root = _source(c, auth, user, rid)
    if root["number_series"] != "A" or not root["single_project"] or root["archived"]:
        raise Conflict(
            "Select an assembly in a single active project or an administrator-owned projectless assembly"
        )
    pin = native_baseline.latest(c, rid)
    if (
        not pin
        or not c.execute(
            "SELECT 1 FROM dataset_manifests WHERE dataset_id=?", (pin["dataset_id"],)
        ).fetchone()
    ):
        raise Conflict("Publish the assembly with its managed CAD links before copying")
    manifest = manifests._read(c, user, pin["dataset_id"])
    if manifest.get("frame_members") or manifest["source_file_id"] != pin["file_id"]:
        raise Conflict("Managed frame masters or inconsistent manifests cannot be copied")
    refs = manifest["references"]
    pins = {rid: pin}
    for ref in refs:
        child = ref["target_revision_id"]
        target = {key: ref["target_" + key] for key in ("dataset_id", "file_id")}
        if child == rid or pins.setdefault(child, target) != target:
            raise Conflict("Each component revision must resolve to one native snapshot")
    manifests.validate_targets(
        c, user, auth, {ref["target_revision_id"]: ref for ref in refs}.values()
    )
    bom = [
        dict(row)
        for row in c.execute(
            "SELECT component_revision_id,quantity,position FROM bom_lines WHERE parent_revision_id=? ORDER BY position",
            (rid,),
        )
    ]
    children = set(pins) - {rid}
    children.update(line["component_revision_id"] for line in bom)
    children.update(o["revision_id"] for o in manifest.get("standard_occurrences", []))
    if not selected <= children or rid in children:
        raise Conflict("Choose only direct eligible part revisions")
    counters = dict(c.execute("SELECT series,next_value FROM series_counters"))
    rows = []
    evidence = {}
    for source in [root] + [_source(c, auth, user, key) for key in sorted(children)]:
        key = source["revision_id"]
        snapshot = pins.get(key)
        series = source["number_series"]
        current = native_baseline.latest(c, key) if snapshot else None
        eligible = bool(
            series == "P"
            and snapshot
            and source["single_project"]
            and source["project_id"] == root["project_id"]
            and snapshot == current
            and c.execute(
                "SELECT 1 FROM dataset_manifests m WHERE dataset_id=? AND source_file_id=? "
                "AND NOT EXISTS(SELECT 1 FROM dataset_references WHERE dataset_id=m.dataset_id) "
                "AND NOT EXISTS(SELECT 1 FROM frame_member_evidence WHERE dataset_id=m.dataset_id)",
                (snapshot["dataset_id"], snapshot["file_id"]),
            ).fetchone()
        )
        if key in selected and not eligible:
            raise Conflict(
                "Only directly linked, current native leaf parts in the same project may be duplicated"
            )
        copy = key == rid or key in selected
        number = source["number"]
        if copy:
            value = counters.get(series, 1)
            if value > 999999:
                raise Conflict("Numbering series exhausted")
            counters[series] = value + 1
            number = f"{series}{value:06d}"
            description = DescriptionService.read_in(c, key)
            if description["material_revision_id"]:
                auth.require_read_revision(user, description["material_revision_id"], c)
            evidence[key] = dict(
                source=source,
                description=description,
                properties=MaterialService._properties(c, key),
                manifest=manifest
                if key == rid
                else manifests._read(c, user, snapshot["dataset_id"]),
            )
        rows.append(
            dict(
                revision_id=key,
                number=source["number"],
                revision=source["revision"],
                name=source["name"],
                dataset_id=snapshot["dataset_id"] if snapshot else None,
                file_id=snapshot["file_id"] if snapshot else None,
                action="copy" if copy else "reuse",
                target_number=number,
                can_duplicate=eligible,
                newer_upload=snapshot != current,
            )
        )
    plan = dict(name=name or root["name"], rows=rows)
    payload = json.dumps([user.id, plan, evidence, bom], sort_keys=True)
    plan["plan_id"] = hashlib.sha256(payload.encode()).hexdigest()
    return plan, evidence, bom


def _copy_native(c, storage, user, row, target, manifest, mapping):
    now = datetime.now(UTC).isoformat()
    file = c.execute("SELECT * FROM files WHERE id=?", (row["file_id"],)).fetchone()
    try:
        storage.verify(file["storage_key"], file["content_hash"], file["byte_size"])
    except (StorageError, OSError) as exc:
        raise Conflict("Native file integrity check failed") from exc
    ds, fid = target["dataset_id"], target["file_id"]
    c.execute(
        "INSERT INTO files(id,content_hash,byte_size,media_type,original_filename,storage_key,created_by,created_at) "
        "SELECT ?,content_hash,byte_size,media_type,original_filename,storage_key,?,? FROM files WHERE id=?",
        (fid, user.id, now, file["id"]),
    )
    c.execute(
        "INSERT INTO datasets(id,revision_id,dataset_type,name,created_by,created_at) VALUES (?,?,'native_cad',?,?,?)",
        (ds, target["revision_id"], target["number"], user.id, now),
    )
    c.execute("INSERT INTO dataset_files(dataset_id,file_id) VALUES (?,?)", (ds, fid))
    c.execute(
        "INSERT INTO dataset_manifests(dataset_id,source_file_id,profile,created_by,created_at) VALUES (?,?,?,?,?)",
        (ds, fid, manifest["profile"], user.id, now),
    )
    for ref in manifest["references"]:
        child = mapping.get(ref["target_revision_id"])
        if child:
            ref = dict(
                ref, **{"target_" + k: child[k] for k in ("revision_id", "dataset_id", "file_id")}
            )
        c.execute(
            "INSERT INTO dataset_references(id,dataset_id,object_name,property_name,target_revision_id,"
            "target_dataset_id,target_file_id,target_object_name,target_subelement) VALUES (?,?,?,?,?,?,?,?,?)",
            (str(uuid4()), ds, *(ref[k] for k in REFERENCE_FIELDS), ref.get("target_subelement")),
        )
    c.execute(
        "INSERT INTO dataset_standard_occurrences SELECT ?,object_name,occurrence_id,revision_id,geometry_json "
        "FROM dataset_standard_occurrences WHERE dataset_id=?",
        (ds, row["dataset_id"]),
    )
    c.execute(
        "INSERT INTO dataset_descriptions SELECT ?,payload_json FROM dataset_descriptions WHERE dataset_id=?",
        (ds, row["dataset_id"]),
    )
    c.execute(
        "INSERT INTO dataset_part_mass SELECT ?,json_set(payload_json,'$.revision_id',?) FROM dataset_part_mass WHERE dataset_id=?",
        (ds, target["revision_id"], row["dataset_id"]),
    )


def save_as(
    database, storage, items, manifests, user, rid, name, duplicate_revision_ids, plan_id=None
):
    selected = set(duplicate_revision_ids)
    intent = json.dumps([rid, name, sorted(selected)])
    auth = manifests.authorization
    revisions = manifests.revisions
    if plan_id is None:
        with database.connection() as c:
            c.execute("BEGIN")
            return _plan(c, manifests, user, rid, name, selected)[0]
    with database.transaction() as c:
        prior = c.execute(
            "SELECT request_json,result_json FROM assembly_copy_operations WHERE actor_id=? AND plan_id=?",
            (user.id, plan_id),
        ).fetchone()
        if prior:
            if prior["request_json"] != intent:
                raise Conflict("The copy request differs from its original plan")
            result = json.loads(prior["result_json"])
            auth.require_read_revision(user, rid, c)
            auth.require_read_revision(user, result["revision_id"], c)
            return result
        plan, evidence, bom = _plan(c, manifests, user, rid, name, selected)
        if plan["plan_id"] != plan_id:
            raise Conflict("Copy inputs or available numbers changed. Preview again.")
        mapping = {}
        for row in plan["rows"]:
            if row["action"] != "copy":
                continue
            key = row["revision_id"]
            source = evidence[key]["source"]
            description = evidence[key]["description"]
            title = plan["name"] if key == rid else row["name"]
            item = items.create_item(
                kind=ItemKind.ASSEMBLY if key == rid else ItemKind.PART,
                name=title,
                description=title if key == rid else description["description"],
                created_by=user.id,
                project_id=source["project_id"],
                source_language=source["source_language"],
                change_note=f"Copied from {row['number']} revision {row['revision']}",
                connection=c,
            )
            if item.number != row["target_number"]:
                raise Conflict("Number allocation changed. Preview again.")
            new = item.current_revision_id
            mapping[key] = dict(
                item_id=item.id,
                revision_id=new,
                number=item.number,
                name=title,
                dataset_id=str(uuid4()),
                file_id=str(uuid4()),
            )
            c.execute(
                "UPDATE revision_descriptions SET material_revision_id=? WHERE revision_id=?",
                (description["material_revision_id"], new),
            )
            c.execute(
                "INSERT INTO part_physical_assignments SELECT ?,snapshot_json FROM part_physical_assignments WHERE revision_id=?",
                (new, key),
            )
            c.execute(
                "INSERT INTO revision_material_data SELECT ?,specification_json FROM revision_material_data WHERE revision_id=?",
                (new, key),
            )
        for line in bom:
            child = line["component_revision_id"]
            c.execute(
                "INSERT INTO bom_lines(id,parent_revision_id,component_revision_id,quantity,position,created_by,created_at) VALUES (?,?,?,?,?,?,?)",
                (
                    str(uuid4()),
                    mapping[rid]["revision_id"],
                    mapping.get(child, {}).get("revision_id", child),
                    line["quantity"],
                    line["position"],
                    user.id,
                    datetime.now(UTC).isoformat(),
                ),
            )
        for row in reversed(plan["rows"]):
            key = row["revision_id"]
            if key in mapping:
                target = mapping[key]
                _copy_native(c, storage, user, row, target, evidence[key]["manifest"], mapping)
                revisions._audit(
                    c,
                    user.id,
                    "revision.copied",
                    "ItemRevision",
                    target["revision_id"],
                    datetime.now(UTC),
                    dict(
                        plan_id=plan_id,
                        source_revision_id=key,
                        source_dataset_id=row["dataset_id"],
                        source_file_id=row["file_id"],
                    ),
                )
                revisions.check_in(user, target["revision_id"], connection=c)
        result = mapping[rid]
        c.execute(
            "INSERT INTO assembly_copy_operations VALUES (?,?,?,?)",
            (user.id, plan_id, intent, json.dumps(result)),
        )
        return result
