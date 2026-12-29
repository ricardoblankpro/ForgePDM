"""Read two revisions, their current engineering BOMs and exact file observations together."""

from collections import defaultdict
from decimal import Decimal, localcontext

from forgepdm.application import bom_reports
from forgepdm.application.descriptions import DescriptionService
from forgepdm.domain.entities import Conflict, NotFound


def _revision(connection, revision_id):
    row = connection.execute(
        "SELECT r.id AS revision_id, r.label AS revision_label, r.lifecycle_state, "
        "r.change_note, r.item_id, i.number AS item_number, i.kind AS item_kind "
        "FROM item_revisions r JOIN items i ON i.id=r.item_id WHERE r.id=?",
        (revision_id,),
    ).fetchone()
    description = DescriptionService.read_in(connection, revision_id)["description"]
    return {**row, "description": description}


def _files(connection, revision_id, file_id):
    # Use the same latest-native ordering as the publication baseline fence.
    rows = connection.execute(
        "SELECT d.id AS dataset_id, d.dataset_type, d.name AS dataset_name, d.created_at, "
        "f.id AS file_id, f.original_filename, f.content_hash, f.byte_size, "
        "p.source_dataset_id, p.source_file_id, page.page_name, page.page_label "
        "FROM datasets d JOIN dataset_files df ON df.dataset_id=d.id "
        "JOIN files f ON f.id=df.file_id "
        "LEFT JOIN drawing_pages page ON page.dataset_id=d.id AND page.file_id=f.id "
        "LEFT JOIN drawing_publications p ON p.id=page.publication_id "
        "WHERE d.revision_id=? ORDER BY d.created_at DESC,d.rowid DESC,df.rowid DESC",
        (revision_id,),
    )
    native = None
    documents = []
    for row in rows:
        if row["dataset_type"] != "native_cad":
            documents.append(dict(row))
        elif native is None and (file_id is None or file_id == row["file_id"]):
            native = dict(row)
    if file_id is not None and native is None:
        raise NotFound("native file unavailable")
    return native, documents


def _file_status(left, right):
    if not left and not right:
        return "unavailable"
    if not left:
        return "added"
    if not right:
        return "removed"
    return "unchanged" if left["content_hash"] == right["content_hash"] else "file_changed"


def _documents(left, right):
    # Attachments lack a stable cross-revision identity. Compare the multiset of
    # typed contents, preserving duplicates and each PDF's independent source pin.
    matches = defaultdict(list)
    for row in reversed(right):
        matches[row["dataset_type"], row["content_hash"]].append(row)
    changes = []
    used = set()
    for row in left:
        candidates = matches[row["dataset_type"], row["content_hash"]]
        other = candidates.pop() if candidates else None
        if other:
            used.add((other["dataset_id"], other["file_id"]))
        changes.append({"left": row, "right": other, "status": _file_status(row, other)})
    for row in right:
        if (row["dataset_id"], row["file_id"]) not in used:
            changes.append({"left": None, "right": row, "status": "added"})
    return changes


def _direct_bom(connection, database, authorization, user, revision):
    if revision["item_kind"] != "assembly":
        revision["bom_token"] = None
        return []
    report = bom_reports.read_in(connection, database, authorization, user, revision["revision_id"])
    revision["bom_token"] = report["token"]
    fields = (
        "id",
        "item_id",
        "item_number",
        "component_revision_id",
        "revision_label",
        "quantity",
        "position",
    )
    return [{key: row[key] for key in fields} for row in report["views"]["direct"]]


def _bom_changes(left, right):
    # Pair repeated items only where the position agrees or one unambiguous
    # candidate remains. Never infer a replacement from a matching label.
    remaining = {row["position"]: row for row in right}
    pairs = {}
    unmatched = defaultdict(list)
    for row in left:
        position = row["position"]
        other = remaining.get(position)
        if other and other["item_id"] == row["item_id"]:
            pairs[position] = remaining.pop(position)
        else:
            unmatched[row["item_id"]].append(position)
    by_item = defaultdict(list)
    for row in remaining.values():
        by_item[row["item_id"]].append(row["position"])
    for item, positions in unmatched.items():
        if len(positions) == len(by_item[item]) == 1:
            pairs[positions[0]] = remaining.pop(by_item[item][0])

    changes = []
    for row in left:
        other = pairs.get(row["position"])
        fields = []
        if other is None:
            fields.append("removed")
        else:
            if row["component_revision_id"] != other["component_revision_id"]:
                fields.append("revision")
            if Decimal(row["quantity"]) != Decimal(other["quantity"]):
                fields.append("quantity")
            if row["position"] != other["position"]:
                fields.append("position")
        changes.append({"left": row, "right": other, "changes": fields or ["unchanged"]})
    for row in remaining.values():
        changes.append({"left": None, "right": row, "changes": ["added"]})
    return changes


def compare_revisions(
    database, authorization, user, revision_id, other_revision_id, file_id=None, other_file_id=None
):
    with database.connection() as connection, localcontext() as context:
        connection.execute("BEGIN")
        context.prec = 4096  # Match the precision used by the BOM report token.
        authorization.require_read_revision(user, revision_id, connection)
        authorization.require_read_revision(user, other_revision_id, connection)
        left = _revision(connection, revision_id)
        right = _revision(connection, other_revision_id)
        if left["item_id"] != right["item_id"] or revision_id == other_revision_id:
            raise Conflict("Choose two different revisions of the same item")
        left["cad"], left_docs = _files(connection, revision_id, file_id)
        right["cad"], right_docs = _files(connection, other_revision_id, other_file_id)
        left_lines = _direct_bom(connection, database, authorization, user, left)
        right_lines = _direct_bom(connection, database, authorization, user, right)
    return {
        "left": left,
        "right": right,
        "cad_status": _file_status(left["cad"], right["cad"]),
        "bom": _bom_changes(left_lines, right_lines),
        "documents": _documents(left_docs, right_docs),
    }
