"""Optional optimistic publication fence; absent fields preserve legacy replays."""

from uuid import UUID

from forgepdm.domain.entities import Conflict


def normalize(value):
    if value is None:
        return None
    if not isinstance(value, dict) or set(value) != {"dataset_id", "file_id"}:
        raise ValueError("expected baseline requires dataset_id and file_id")
    result = {key: str(UUID(v)) if v is not None else None for key, v in value.items()}
    if (result["dataset_id"] is None) != (result["file_id"] is None):
        raise ValueError("expected baseline identifiers must both be present or null")
    return result


def latest(connection, revision_id):
    row = connection.execute(
        "SELECT d.id AS dataset_id,df.file_id FROM datasets d JOIN dataset_files df ON df.dataset_id=d.id "
        "WHERE d.revision_id=? AND d.dataset_type='native_cad' ORDER BY d.created_at DESC,d.rowid DESC,df.rowid DESC LIMIT 1",
        (revision_id,),
    ).fetchone()
    return dict(row) if row else None


def require(connection, revision_id, expected):
    expected = normalize(expected)
    if expected is None:
        return
    actual = latest(connection, revision_id) or {"dataset_id": None, "file_id": None}
    if actual != expected:
        raise Conflict(
            "A newer native snapshot exists. Check Out and use the latest server snapshot before publishing."
        )
