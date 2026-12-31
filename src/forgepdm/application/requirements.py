"""Advisory numeric requirements and verification against a pinned CAD upload."""

from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

from forgepdm.application.management import ManagementService
from forgepdm.application.native_baseline import latest
from forgepdm.domain.entities import Conflict, NotFound

UNITS = {
    "length": ("mm", "cm", "m", "in"),
    "mass": ("g", "kg"),
    "force": ("N", "kN"),
    "pressure": ("Pa", "kPa", "MPa"),
    "angle": ("deg", "rad"),
    "temperature": ("degC", "K"),
    "ratio": ("1", "%"),
}


def within_limits(requirement, observed):
    """Inclusive bounds. An unbounded nominal alone calls for exact equality."""
    low, high = requirement["minimum"], requirement["maximum"]
    value = Decimal(observed)
    if low is None and high is None:
        return value == Decimal(requirement["nominal"])
    return (low is None or value >= Decimal(low)) and (high is None or value <= Decimal(high))


def report(c, revision_id, history=False):
    """Caller owns a read transaction and checks access to this exact revision."""
    source = latest(c, revision_id)
    records = {}
    for row in c.execute(
        """SELECT * FROM requirement_versions v WHERE revision_id=?
        AND (? OR version=(SELECT MAX(version) FROM requirement_versions
            WHERE revision_id=v.revision_id AND code=v.code))
        ORDER BY code,version""",
        (revision_id, history),
    ):
        records[row["id"]] = dict(row, status="unverified", verifications=[])
    if records:
        for row in c.execute(
            """SELECT m.*,f.content_hash FROM requirement_verifications m
            JOIN requirement_versions v ON v.id=m.requirement_id
            JOIN files f ON f.id=m.file_id
            WHERE v.revision_id=? ORDER BY m.requirement_id,m.sequence""",
            (revision_id,),
        ):
            if row["requirement_id"] in records:
                record = records[row["requirement_id"]]
                record["verifications"].append(dict(row))
                pin = {"dataset_id": row["dataset_id"], "file_id": row["file_id"]}
                record["status"] = row["result"] if source == pin else "stale"
    return {"revision_id": revision_id, "source": source, "requirements": list(records.values())}


def define(c, actor, revision_id, code, data):
    if data["unit"] not in UNITS.get(data["kind"], ()):
        raise ValueError("Unsupported quantity kind or incompatible unit")
    low, high, nominal = data["minimum"], data["maximum"], data["nominal"]
    if not any((low, high, nominal)):
        raise ValueError("Provide a limit or nominal")
    if low is not None and high is not None and Decimal(low) > Decimal(high):
        raise ValueError("Minimum exceeds maximum")
    if nominal is not None and not within_limits(data, nominal):
        raise ValueError("Nominal must be within limits")
    version = c.execute(
        "SELECT COALESCE(MAX(version),0) FROM requirement_versions WHERE revision_id=? AND code=?",
        (revision_id, code),
    ).fetchone()[0]
    if data["expected_version"] != version:
        raise Conflict("Refresh the requirement version")
    row = dict(
        data,
        id=str(uuid4()),
        revision_id=revision_id,
        code=code,
        version=version + 1,
        created_by=actor.id,
        created_at=datetime.now(UTC).isoformat(),
    )
    c.execute(
        """INSERT INTO requirement_versions
        (id,revision_id,code,version,kind,unit,minimum,maximum,nominal,source,rationale,method,created_by,created_at)
        VALUES (:id,:revision_id,:code,:version,:kind,:unit,:minimum,:maximum,:nominal,:source,:rationale,:method,:created_by,:created_at)""",
        row,
    )
    _record(c, actor, revision_id, "requirement.defined", row["id"], row["created_at"])
    return {"id": row["id"], "version": row["version"]}


def verify(c, actor, revision_id, code, data):
    requirement = c.execute(
        "SELECT * FROM requirement_versions WHERE revision_id=? AND code=? ORDER BY version DESC LIMIT 1",
        (revision_id, code),
    ).fetchone()
    if requirement is None:
        raise NotFound("Requirement unavailable")
    if data["requirement_id"] != requirement["id"]:
        raise Conflict("Requirement changed. Review the latest version.")
    sequence = c.execute(
        "SELECT COALESCE(MAX(sequence),0) FROM requirement_verifications WHERE requirement_id=?",
        (requirement["id"],),
    ).fetchone()[0]
    if data["expected_sequence"] != sequence:
        raise Conflict("Refresh the verification history")
    if latest(c, revision_id) != {"dataset_id": data["dataset_id"], "file_id": data["file_id"]}:
        raise Conflict("An exact latest native CAD upload is required")
    if data["unit"] != requirement["unit"]:
        raise ValueError("Use the exact requirement unit")
    result = "pass" if within_limits(requirement, data["observed"]) else "fail"
    row = dict(
        data,
        id=str(uuid4()),
        sequence=sequence + 1,
        result=result,
        created_by=actor.id,
        created_at=datetime.now(UTC).isoformat(),
    )
    c.execute(
        """INSERT INTO requirement_verifications
        (id,requirement_id,sequence,dataset_id,file_id,observed,evidence,result,created_by,created_at)
        VALUES (:id,:requirement_id,:sequence,:dataset_id,:file_id,:observed,:evidence,:result,:created_by,:created_at)""",
        row,
    )
    _record(c, actor, revision_id, "requirement.verified", row["id"], row["created_at"])
    return {"id": row["id"], "sequence": row["sequence"], "result": result}


def _record(c, actor, revision_id, event, record_id, now):
    c.execute("UPDATE item_revisions SET modified_at=? WHERE id=?", (now, revision_id))
    ManagementService.audit(c, actor, event, "ItemRevision", revision_id, {"record_id": record_id})
