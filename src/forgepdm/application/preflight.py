"""Read-only observations for a possible release, independent of the transition itself."""

from datetime import UTC, datetime

from forgepdm.application import automatic_bom, native_baseline
from forgepdm.application.manifests import ManifestService
from forgepdm.domain.entities import User


def _finding(code, area, message):
    return {"code": code, "area": area, "message": message}


def _lifecycle(connection, revision):
    if revision["lifecycle_state"] != "working":
        yield _finding("not_working", "Lifecycle", "Only a Working revision can be released.")
    checkout = connection.execute(
        "SELECT expires_at FROM checkouts WHERE revision_id=? AND released_at IS NULL",
        (revision["revision_id"],),
    ).fetchone()
    if checkout and datetime.fromisoformat(checkout["expires_at"]) > datetime.now(UTC):
        yield _finding("active_checkout", "Checkout", "Check in or release the active checkout.")
    if (
        revision["number_series"] == "M"
        and not connection.execute(
            "SELECT 1 FROM revision_descriptions WHERE revision_id=? AND trim(description)!=''",
            (revision["revision_id"],),
        ).fetchone()
    ):
        yield _finding("missing_description", "Material", "Enter a raw material description.")


def _component_pins(connection, manifest, findings):
    # Embedded Fasteners identify a revision through the saved occurrence. They
    # do not need a separate native dataset. Frame members carry full file pins.
    covered = {row["revision_id"] for row in manifest.get("standard_occurrences", [])}
    pins = {}
    for ref in manifest["references"]:
        if ref["property_name"] == "LinkedObject":
            covered.add(ref["target_revision_id"])
        pins[ref["object_name"], ref["property_name"]] = ref
    for member in manifest.get("frame_members", {}).get("members", []):
        pins[member["member_id"], "Frame member"] = member
        covered.add(member["target_revision_id"])

    for (name, kind), pin in sorted(pins.items()):
        valid = connection.execute(
            "SELECT 1 FROM datasets d JOIN dataset_files df ON df.dataset_id=d.id "
            "WHERE d.revision_id=? AND d.dataset_type='native_cad' AND d.id=? AND df.file_id=?",
            (pin["target_revision_id"], pin.get("target_dataset_id"), pin.get("target_file_id")),
        ).fetchone()
        if not valid:
            findings.append(
                _finding("invalid_pin", "CAD", f"Verify the file reference for {name} ({kind}).")
            )
    return covered


def _required_pdf(connection, revision_id, source):
    # A later manual export from an older upload does not invalidate a current PDF.
    row = connection.execute(
        "SELECT max(p.source_dataset_id=? AND p.source_file_id=?) AS current "
        "FROM drawing_publications p JOIN drawing_pages page ON page.publication_id=p.id "
        "WHERE p.revision_id=?",
        (source.get("dataset_id"), source.get("file_id"), revision_id),
    ).fetchone()
    if row["current"] is None:
        return _finding("missing_pdf", "Drawings", "Publish a PDF for the latest native CAD.")
    if not row["current"]:
        return _finding(
            "stale_pdf", "Drawings", "Published PDFs refer to earlier CAD. Publish a current PDF."
        )
    return None


def evaluate(manifests: ManifestService, user: User, revision_id: str, require_pdf: bool = False):
    """Check the latest native publication and direct BOM in one read snapshot."""
    with manifests.database.connection() as connection:
        connection.execute("BEGIN")
        access = manifests.authorization.require_read_revision
        access(user, revision_id, connection)
        revision = connection.execute(
            "SELECT r.id AS revision_id,r.label AS revision_label,r.lifecycle_state,"
            "i.number AS item_number,i.number_series FROM item_revisions r "
            "JOIN items i ON i.id=r.item_id WHERE r.id=?",
            (revision_id,),
        ).fetchone()
        findings = list(_lifecycle(connection, revision))
        source = native_baseline.latest(connection, revision_id)
        covered = None
        if source:
            if not connection.execute(
                "SELECT 1 FROM dataset_manifests WHERE dataset_id=?", (source["dataset_id"],)
            ).fetchone():
                findings.append(
                    _finding(
                        "missing_manifest",
                        "CAD",
                        "The upload has no dependency manifest. Republish CAD to verify component pins.",
                    )
                )
            else:
                manifest = manifests._read(connection, user, source["dataset_id"])
                if manifest["source_file_id"] != source["file_id"]:
                    findings.append(
                        _finding(
                            "source_mismatch",
                            "CAD",
                            "The dependency manifest identifies a different source file.",
                        )
                    )
                else:
                    covered = _component_pins(connection, manifest, findings)
        elif revision["number_series"] in ("A", "P") or require_pdf:
            findings.append(
                _finding("missing_cad", "CAD", "No native upload is available to check.")
            )

        lines = connection.execute(
            "SELECT b.position,r.id,r.lifecycle_state,i.number,r.label FROM bom_lines b "
            "JOIN item_revisions r ON r.id=b.component_revision_id JOIN items i ON i.id=r.item_id "
            "WHERE b.parent_revision_id=? ORDER BY b.position",
            (revision_id,),
        )
        for line in lines:
            access(user, line["id"], connection)
            label = f"Position {line['position']} · {line['number']}-{line['label']}"
            if line["lifecycle_state"] != "released":
                findings.append(
                    _finding("unreleased_component", "BOM", f"{label} must be released first.")
                )
            if covered is not None and line["id"] not in covered:
                findings.append(
                    _finding(
                        "missing_pin",
                        "BOM",
                        f"{label} has no matching CAD component pin. Review this line.",
                    )
                )
        policy = automatic_bom.read(connection, revision_id)
        if policy["enabled"] and (policy["result"] or {}).get("status") == "needs_review":
            findings.append(
                _finding(
                    "bom_needs_review",
                    "BOM",
                    "Open BOM / Mass in FreeCAD and review the automatic BOM.",
                )
            )
        if require_pdf:
            issue = _required_pdf(connection, revision_id, source or {})
            if issue:
                findings.append(issue)
        return {
            **dict(revision),
            "source": source,
            "require_pdf": require_pdf,
            "passed": not findings,
            "findings": findings,
        }
