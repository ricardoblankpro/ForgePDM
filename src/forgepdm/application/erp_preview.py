"""Dry run of released assembly quantities. No external services or persisted drafts."""

from collections import Counter
from decimal import Decimal, localcontext

from forgepdm.application import automatic_bom, bom_reports
from forgepdm.application.evidence import digest
from forgepdm.application.localization import localize_report
from forgepdm.domain.entities import Conflict


def preview(database, authorization, user, revision_id, bom_token, mappings, language=None):
    by_revision = {m["revision_id"]: m for m in mappings}
    if len(by_revision) != len(mappings):
        raise ValueError("Supply at most one mapping per exact revision")
    with database.connection() as c, localcontext() as context:
        c.execute("PRAGMA query_only=ON")
        c.execute("BEGIN")
        context.prec = 4096
        report = bom_reports.read_in(c, database, authorization, user, revision_id)
        if language is not None:
            localize_report(c, report, language)
        if report["token"] != bom_token:
            raise Conflict("Refresh the exact BOM report and review mappings again")
        state = c.execute(
            "SELECT lifecycle_state FROM item_revisions WHERE id=?", (revision_id,)
        ).fetchone()[0]
        if state != "released":
            raise Conflict("ERP preview requires a Released assembly revision")
        return _map(c, report, by_revision)


def _map(c, report, by_revision):
    revision_id = report["revision_id"]
    rows = report["views"]["indented"]
    identities = {row["component_revision_id"] for row in rows} | {revision_id}
    if by_revision.keys() - identities:
        raise ValueError("Mapping outside the selected BOM. Review exact revision IDs.")
    # Distinct source revisions must not collapse into one ERP Item by accident.
    codes = Counter(m["item_code"].casefold() for m in by_revision.values() if m["item_code"])
    findings = []
    checked = {}
    incomplete = {tuple(issue["path"]) for issue in report["structure_issues"]}

    def project(rid, record, kind, quantity, path):
        mapping = by_revision.get(rid)
        valid = True

        def issue(code, message):
            nonlocal valid
            valid = False
            findings.append(dict(code=code, revision_id=rid, path=path, message=message))

        if record.get("lifecycle_state", "released") != "released":
            issue("not_released", "Every component revision must remain Released.")
        if tuple(path) in incomplete:
            issue("incomplete_structure", "Assembly has no stored BOM lines.")
        if kind == "assembly":
            if rid not in checked:
                status = automatic_bom.read(c, rid)["result"] or {}
                checked[rid] = status.get("status") == "needs_review"
            if checked[rid]:
                issue("bom_review", "Review the stored BOM against published CAD.")
        if not mapping or not mapping["item_code"]:
            issue("unmapped_item", "Map this exact revision to an ERPNext Item code.")
        elif codes[mapping["item_code"].casefold()] > 1:
            issue("ambiguous_item", "Distinct revisions map to the same ERPNext Item code.")
        if not mapping or not all(mapping[k] for k in ("source_uom", "uom", "conversion_factor")):
            issue("unmapped_uom", "Supply the engineering unit, target UoM and conversion factor.")
        elif mapping["source_uom"] == mapping["uom"] and Decimal(mapping["conversion_factor"]) != 1:
            issue("invalid_conversion", "Identical units require a factor of one.")
        return dict(
            revision_id=rid,
            item_number=record["item_number"],
            revision_label=record["revision_label"],
            item_kind=kind,
            path=path,
            quantity_per_root=quantity,
            mapping=mapping,
            mapped_quantity_per_root=format(
                Decimal(quantity) * Decimal(mapping["conversion_factor"]), "f"
            )
            if valid
            else None,
        )

    root = project(revision_id, report, "assembly", "1", [])
    projected = []
    for row in rows:
        entry = project(
            row["component_revision_id"], row, row["item_kind"], row["total_quantity"], row["path"]
        )
        entry.update(
            line_id=row["id"],
            parent_revision_id=row["parent_revision_id"],
            position_path=row["position_path"],
            quantity_per_parent=row["quantity_per_parent"],
        )
        projected.append(entry)
    return dict(
        revision_id=revision_id,
        bom_token=report["token"],
        mapping_token=digest(by_revision),
        basis=report["basis"],
        quantity_basis=report["quantity_basis"],
        structure_complete=report["structure_complete"],
        ready_for_review=not findings,
        findings=findings,
        root=root,
        rows=projected,
    )
