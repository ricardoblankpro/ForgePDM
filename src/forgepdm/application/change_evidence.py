"""Permission-filtered reverse dependencies and reproducible change review input."""

from collections import deque
from datetime import UTC, datetime

from forgepdm.application.change_control import objects, revision
from forgepdm.application.requirements import report as requirements_report
from forgepdm.domain.entities import Conflict, Forbidden, NotFound


def rows(c, sql, *params):
    return [dict(r) for r in c.execute(sql, params)]


def parents(c, rid, pin):
    for line in rows(c, "SELECT * FROM bom_lines WHERE component_revision_id=? ORDER BY id", rid):
        yield dict(kind="bom", **line)
    for row in rows(
        c,
        """SELECT r.*,d.revision_id parent_revision_id,m.source_file_id
        FROM dataset_references r JOIN datasets d ON d.id=r.dataset_id
        JOIN dataset_manifests m ON m.dataset_id=d.id WHERE r.target_revision_id=? ORDER BY r.id""",
        rid,
    ):
        if pin and pin != (row["target_dataset_id"], row["target_file_id"]):
            continue
        yield dict(
            kind="parameter"
            if row["property_name"] in ("ExpressionEngine", "VarSet", "Parameters")
            else "cad",
            **row,
        )
    for row in rows(
        c,
        "SELECT revision_id parent_revision_id FROM revision_descriptions WHERE material_revision_id=? ORDER BY revision_id",
        rid,
    ):
        yield dict(kind="material", component_revision_id=rid, **row)
    for row in rows(
        c,
        "SELECT * FROM material_bom_lines WHERE component_revision_id=? ORDER BY parent_revision_id,position",
        rid,
    ):
        yield dict(kind="material_bom", **row)
    for row in rows(
        c,
        """SELECT s.dataset_id,s.occurrence_id,s.object_name,d.revision_id parent_revision_id,m.source_file_id
        FROM dataset_standard_occurrences s JOIN datasets d ON d.id=s.dataset_id JOIN dataset_manifests m ON m.dataset_id=d.id
        WHERE s.revision_id=? ORDER BY s.dataset_id,s.occurrence_id""",
        rid,
    ):
        yield dict(kind="standard", component_revision_id=rid, **row)


def impact(c, auth, user, seeds):
    queue = deque((rid, None, [], {rid}) for rid in sorted(set(seeds)))
    paths = []
    complete = True
    while queue:
        rid, pin, path, visited = queue.popleft()
        auth.require_read_revision(user, rid, c)
        for edge in parents(c, rid, pin):
            parent = edge["parent_revision_id"]
            if parent in visited:
                continue
            try:
                auth.require_read_revision(user, parent, c)
            except (Forbidden, NotFound):
                complete = False
                continue
            if len(paths) >= 2000 or len(path) >= 32:
                return dict(paths=paths, complete=False)
            r = revision(c, parent)
            edge.update(parent_number=r["number"], parent_label=r["label"], child_revision_id=rid)
            chain = path + [edge]
            paths.append(chain)
            source = (
                (edge["dataset_id"], edge["source_file_id"]) if "source_file_id" in edge else None
            )
            queue.append((parent, source, chain, visited | {parent}))
    return dict(paths=paths, complete=complete)


def attachments(c, cid):
    return rows(
        c,
        """SELECT f.id,f.original_filename,f.byte_size,f.content_hash,f.created_by FROM files f
     JOIN change_attachments a ON a.file_id=f.id WHERE a.change_id=? ORDER BY f.id""",
        cid,
    )


def capture(c, auth, user, order):
    scope = objects(c, order["id"])
    affected = [o["source_id"] for o in scope if o["source_id"]]
    results = {o["result_id"] for o in scope if o["result_id"]}
    targets = results | {o["source_id"] for o in scope if o["action"] == "obsolete"}
    if not targets or any(
        o["action"] == "investigate" or (o["action"] == "revise" and not o["result_id"])
        for o in scope
    ):
        raise Conflict("Resolve investigations and supply all resulting revisions")
    if any(not o["stock"] for o in scope):
        raise Conflict("Record a stock decision for each object")
    analysis = impact(c, auth, user, affected)
    if not analysis["complete"]:
        raise Conflict("Impact assessment incomplete. Review with sufficient project access.")
    if any(p[-1]["parent_revision_id"] not in targets | set(affected) for p in analysis["paths"]):
        raise Conflict("Record a disposition for each impacted parent revision")
    evidence = {}
    contributors = {order["engineer_id"], order["created_by"]}
    replacements = {o["replacement_id"] for o in scope if o["replacement_id"]}
    if replacements.intersection(targets) or any(
        revision(c, r)["lifecycle_state"] != "released" for r in replacements
    ):
        raise Conflict("A replacement must remain Released")
    for rid in sorted(targets | set(affected) | replacements):
        auth.require_read_revision(user, rid, c)
        r = revision(c, rid)
        if rid in targets:
            if c.execute(
                "SELECT 1 FROM checkouts WHERE revision_id=? AND released_at IS NULL AND expires_at>?",
                (rid, datetime.now(UTC).isoformat()),
            ).fetchone():
                raise Conflict("Check in all revisions before submitting or releasing")
            if rid in results:
                if r["lifecycle_state"] != "working" or r["current_revision_id"] != rid:
                    raise Conflict("A result is no longer the current Working revision")
                contributors.add(r["created_by"])
                for sql in (
                    "SELECT user_id FROM checkouts WHERE revision_id=?",
                    "SELECT created_by FROM datasets WHERE revision_id=?",
                    "SELECT actor_id FROM audit_events WHERE entity_id=? AND actor_id IS NOT NULL",
                ):
                    contributors.update(row[0] for row in c.execute(sql, (rid,)))
            elif r["lifecycle_state"] != "released":
                raise Conflict("Only released revisions can become obsolete")
        info = dict(revision=r)
        # Keep previously frozen submissions byte-compatible when no requirements exist.
        requirements = requirements_report(c, rid, history=True)["requirements"]
        if requirements:
            info["requirements"] = requirements
        info["descriptions"] = rows(
            c,
            """SELECT s.id,s.field,v.version,v.text,v.language FROM localized_text_sources s
            JOIN localized_source_versions v ON v.source_id=s.id AND v.version=s.current_version
            WHERE s.revision_id=? OR (s.revision_id IS NULL AND s.item_id=?) ORDER BY s.id""",
            rid,
            r["item_id"],
        )
        if rid in results:
            info["checkout_history"] = rows(
                c,
                "SELECT id,version,released_at FROM checkouts WHERE revision_id=? ORDER BY id",
                rid,
            )
        for table in (
            "revision_material_data",
            "revision_descriptions",
            "revision_automatic_bom",
            "part_physical_assignments",
            "material_physical_links",
            "material_boms",
            "revision_reference_mass",
        ):
            info[table] = rows(c, f"SELECT * FROM {table} WHERE revision_id=?", rid)
        info["bom"] = rows(
            c, "SELECT * FROM bom_lines WHERE parent_revision_id=? ORDER BY position", rid
        )
        info["materials"] = rows(
            c, "SELECT * FROM material_bom_lines WHERE parent_revision_id=? ORDER BY position", rid
        )
        info["files"] = rows(
            c,
            """SELECT d.id dataset_id,d.dataset_type,f.id file_id,f.content_hash
            FROM datasets d JOIN dataset_files df ON d.id=df.dataset_id JOIN files f ON df.file_id=f.id
            WHERE d.revision_id=? ORDER BY d.id,df.position""",
            rid,
        )
        info["references"] = rows(
            c,
            "SELECT r.* FROM dataset_references r JOIN datasets d ON r.dataset_id=d.id WHERE d.revision_id=? ORDER BY r.id",
            rid,
        )
        info["drawings"] = rows(
            c,
            "SELECT p.source_dataset_id,p.source_file_id,g.* FROM drawing_publications p JOIN drawing_pages g ON g.publication_id=p.id WHERE p.revision_id=? ORDER BY g.dataset_id,g.position",
            rid,
        )
        info["standards"] = rows(
            c,
            """SELECT s.* FROM dataset_standard_occurrences s JOIN datasets d ON s.dataset_id=d.id
            WHERE d.revision_id=? ORDER BY s.dataset_id,s.occurrence_id""",
            rid,
        )
        for ref in info["standards"]:
            auth.require_read_revision(user, ref["revision_id"], c)
        for ref in info["references"]:
            auth.require_read_revision(user, ref["target_revision_id"], c)
        for row in info["revision_descriptions"]:
            if row["material_revision_id"]:
                auth.require_read_revision(user, row["material_revision_id"], c)
        info["dependencies"] = sorted(
            {line["component_revision_id"] for line in info["bom"] + info["materials"]}
            | {row["revision_id"] for row in info["standards"]}
            | {row["target_revision_id"] for row in info["references"]}
            | {
                row["material_revision_id"]
                for row in info["revision_descriptions"]
                if row["material_revision_id"]
            }
        )
        for child in info["dependencies"]:
            auth.require_read_revision(user, child, c)
            if rid in results and (
                child in targets - results
                or (child not in results and revision(c, child)["lifecycle_state"] != "released")
            ):
                raise Conflict("A component must be released or included in this order")
        evidence[rid] = info
    return dict(
        scope=scope,
        details=order["details"],
        title=order["title"],
        controlled=order["controlled"],
        revisions=evidence,
        impact=analysis,
        contributors=sorted(contributors),
        attachments=attachments(c, order["id"]),
    )


def release_sequence(evidence):
    remaining = {o["result_id"] for o in evidence["scope"] if o["result_id"]}
    while remaining:
        ready = [
            rid
            for rid in sorted(remaining)
            if not any(child in remaining for child in evidence["revisions"][rid]["dependencies"])
        ]
        if not ready:
            raise Conflict("Cyclic release dependencies")
        for rid in ready:
            remaining.remove(rid)
            yield rid
