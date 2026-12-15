"""Revision policy and best-effort engineering BOM publication."""

import json
from collections import Counter
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from forgepdm.application.bom import BOMService
from forgepdm.domain.entities import Conflict, Forbidden, NotFound

PIN = ("target_revision_id", "target_dataset_id", "target_file_id", "target_object_name")


class Occurrence(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: str = Field(min_length=1, max_length=180)
    object_name: str = Field(min_length=1, max_length=255)
    kind: str = Field(pattern="^(link|array|fastener|frame)$")
    occurrence_id: str | None = Field(default=None, max_length=64)
    pin: tuple[str, str, str, str] | None = None


class Candidate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    policy_version: int = Field(ge=1)
    occurrences: list[Occurrence] = Field(default_factory=list, max_length=10000)
    issue: str | None = Field(default=None, max_length=400)


def _policy(connection, revision_id):
    return connection.execute(
        "SELECT * FROM revision_automatic_bom WHERE revision_id=?", (revision_id,)
    ).fetchone()


def _assembly(connection, revision_id):
    return (
        connection.execute(
            "SELECT i.kind FROM items i JOIN item_revisions r ON r.item_id=i.id WHERE r.id=?",
            (revision_id,),
        ).fetchone()["kind"]
        == "assembly"
    )


def read(connection, revision_id):
    row = _policy(connection, revision_id)
    latest = connection.execute(
        "SELECT r.result_json FROM datasets d LEFT JOIN dataset_automatic_bom r ON r.dataset_id=d.id "
        "WHERE d.revision_id=? AND d.dataset_type='native_cad' "
        "ORDER BY d.created_at DESC,d.rowid DESC LIMIT 1",
        (revision_id,),
    ).fetchone()
    result = json.loads(latest[0]) if latest and latest[0] else None
    result = result if row and result and result["policy_version"] == row["version"] else None
    if (
        row
        and row["enabled"]
        and row["accepted_token"] != BOMService._token(connection, revision_id)
        and (not result or result["status"] != "needs_review")
    ):
        result = {
            "status": "needs_review",
            "reason": "The engineering BOM was changed outside automatic publication",
        }
    return {
        "enabled": bool(row and row["enabled"]),
        "version": row["version"] if row else 0,
        "exclusions": json.loads(row["exclusions_json"]) if row else [],
        "result": result,
    }


def _store(connection, revision_id, version, enabled, exclusions, token):
    connection.execute(
        "INSERT INTO revision_automatic_bom VALUES (?,?,?,?,?) "
        "ON CONFLICT(revision_id) DO UPDATE SET version=excluded.version, enabled=excluded.enabled, "
        "exclusions_json=excluded.exclusions_json, accepted_token=excluded.accepted_token",
        (revision_id, version, int(enabled), json.dumps(sorted(exclusions)), token),
    )


def configure(
    bom,
    user,
    revision_id,
    *,
    enabled,
    version,
    exclusions,
    snapshot=None,
    lines=None,
    source_dataset_id=None,
    initialize=False,
):
    with bom.database.transaction() as connection:
        bom.authorization.require_edit_revision(user, revision_id, connection)
        checkout = bom.revisions.require_checkout_owner(user, revision_id, connection)
        if not _assembly(connection, revision_id):
            raise Conflict("Automatic BOM requires an assembly revision")
        current = _policy(connection, revision_id)
        if (current["version"] if current else 0) != version:
            raise Conflict("Automatic BOM settings changed; reopen BOM / Mass")
        token = bom._token(connection, revision_id)
        if enabled:
            source = connection.execute(
                "SELECT id FROM datasets WHERE revision_id=? AND dataset_type='native_cad' "
                "ORDER BY created_at DESC,rowid DESC LIMIT 1",
                (revision_id,),
            ).fetchone()
            if initialize:
                if (
                    exclusions
                    or current
                    or source
                    or connection.execute(
                        "SELECT 1 FROM bom_lines WHERE parent_revision_id=?", (revision_id,)
                    ).fetchone()
                ):
                    raise Conflict("Review the current BOM before enabling automatic updates")
            else:
                if (
                    not snapshot
                    or lines is None
                    or not source
                    or source[0] != source_dataset_id
                    or snapshot["expected_checkout_id"] != checkout.id
                    or snapshot["expected_token"] != token
                ):
                    raise Conflict("CAD, checkout or BOM changed; prepare the review again")
                if _current_lines(connection, revision_id) != _line_values(lines):
                    bom.replace_bom(user, revision_id, lines, connection=connection)
                    token = bom._token(connection, revision_id)
        _store(connection, revision_id, version + 1, enabled, exclusions if enabled else [], token)
        return read(connection, revision_id)


def inherit(connection, previous_id, revision_id):
    prior = _policy(connection, previous_id)
    if prior:
        _store(
            connection,
            revision_id,
            1,
            prior["enabled"],
            json.loads(prior["exclusions_json"]),
            BOMService._token(connection, revision_id),
        )
        if prior["accepted_token"] != BOMService._token(connection, previous_id):
            connection.execute(
                "UPDATE revision_automatic_bom SET accepted_token='' WHERE revision_id=?",
                (revision_id,),
            )


def _line_values(lines):
    return sorted(
        (line["component_revision_id"], Decimal(str(line["quantity"])), line["position"])
        for line in lines
    )


def _current_lines(connection, revision_id):
    return _line_values(
        connection.execute(
            "SELECT component_revision_id,quantity,position FROM bom_lines WHERE parent_revision_id=?",
            (revision_id,),
        )
    )


def _derive(connection, dataset_id, references, frame, candidate, policy):
    if candidate.issue:
        raise Conflict(candidate.issue)
    external = {
        ref["object_name"]: tuple(ref[field] for field in PIN)
        for ref in references
        if ref["property_name"] == "LinkedObject"
    }
    pins = set(external.values())
    standards = {
        row[0]: (row[1], row[2])
        for row in connection.execute(
            "SELECT object_name,occurrence_id,revision_id FROM dataset_standard_occurrences "
            "WHERE dataset_id=?",
            (dataset_id,),
        )
    }
    members = {
        occurrence["object_name"]: (occurrence["occurrence_id"], member["target_revision_id"])
        for member in frame
        for occurrence in member["occurrences"]
    }
    exclusions = set(json.loads(policy["exclusions_json"]))
    known, identities, revisions = set(), set(), Counter()
    for row in candidate.occurrences:
        if row.key in known:
            raise Conflict("Duplicate CAD occurrence identity")
        known.add(row.key)
        if row.kind in ("link", "array"):
            source = external.get(row.object_name)
            if row.pin not in pins or (source is not None and source != row.pin):
                raise Conflict("Component pin differs from the published CAD")
            if row.kind == "array" and source is None:
                raise Conflict("Array source is missing from the published CAD")
            revision_id = row.pin[0]
        else:
            evidence = (standards if row.kind == "fastener" else members).get(row.object_name)
            if not evidence or evidence[0] != row.occurrence_id:
                raise Conflict("Component occurrence differs from the published CAD")
            if (row.kind, row.object_name) in identities:
                raise Conflict("Duplicate published component occurrence")
            identities.add((row.kind, row.object_name))
            revision_id = evidence[1]
        if row.key not in exclusions:
            revisions[revision_id] += 1
    if not exclusions.issubset(known):
        raise Conflict("A remembered exclusion changed; review component selection")
    if identities != {("fastener", name) for name in standards} | {
        ("frame", name) for name in members
    }:
        raise Conflict("Published embedded occurrences differ from BOM capture")
    return revisions


def publish(bom, connection, user, revision_id, dataset_id, references, payload, frame=()):
    """Run inside the native publication, while the original checkout is held."""
    policy = _policy(connection, revision_id)
    if not policy or not policy["enabled"]:
        return None
    result = {"dataset_id": dataset_id, "policy_version": policy["version"]}
    connection.execute("SAVEPOINT automatic_bom")
    try:
        if payload is None:
            raise Conflict("Publication did not include automatic BOM evidence")
        candidate = Candidate.model_validate(payload)
        if candidate.policy_version != policy["version"]:
            raise Conflict("Automatic BOM settings changed; review again")
        if bom._token(connection, revision_id) != policy["accepted_token"]:
            raise Conflict("The engineering BOM was changed outside automatic publication")
        quantities = _derive(connection, dataset_id, references, frame, candidate, policy)
        # Keep existing positions when possible. An exact match does not churn line IDs.
        current = sorted(_current_lines(connection, revision_id), key=lambda line: line[2])
        ordered = list(dict.fromkeys([rev for rev, _, _ in current if rev in quantities]))
        ordered.extend(sorted(set(quantities) - set(ordered)))
        lines = [
            {"component_revision_id": rev, "quantity": quantities[rev], "position": index}
            for index, rev in enumerate(ordered, 1)
        ]
        if (
            len(current) == len(quantities)
            and {rev for rev, _, _ in current} == set(quantities)
            and all(quantities[rev] == qty for rev, qty, _ in current)
        ):
            result["status"] = "current"
        else:
            bom.replace_bom(user, revision_id, lines, connection=connection)
            result["status"] = "updated"
        connection.execute(
            "UPDATE revision_automatic_bom SET accepted_token=? WHERE revision_id=?",
            (bom._token(connection, revision_id), revision_id),
        )
    except (Conflict, Forbidden, NotFound, ValueError) as error:
        connection.execute("ROLLBACK TO automatic_bom")
        result.update(
            status="needs_review",
            reason="Automatic BOM evidence is invalid"
            if isinstance(error, ValidationError)
            else str(error),
        )
    connection.execute("RELEASE automatic_bom")
    connection.execute(
        "INSERT INTO dataset_automatic_bom VALUES (?,?)", (dataset_id, json.dumps(result))
    )
    return result
