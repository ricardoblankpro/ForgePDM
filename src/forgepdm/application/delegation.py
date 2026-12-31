"""Short-lived credentials bound to an interactive session and fixed API operations."""

import secrets
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from forgepdm.application.auth import AuthenticationError, _token_hash, _user
from forgepdm.application.change_control import event
from forgepdm.application.evidence import digest, observe
from forgepdm.domain.entities import Conflict, NotFound

PREFIX = "fpagent_"
READS = {
    "/items",
    "/items/classifications",
    "/items/{item_id}/revisions",
    "/items/{item_id}/where-used",
    "/change-requests",
    "/change-orders",
    "/change-orders/{cid}",
    "/change-orders/{cid}/impact",
    "/revisions/{rid}/impact",
    "/revisions/{rid}/changes",
    "/revisions/{revision_id}",
} | {
    "/revisions/{revision_id}/" + suffix
    for suffix in (
        "datasets",
        "bom",
        "engineering-properties",
        "compare",
        "release-preflight",
        "evidence",
        "bom-report",
        "bom/automatic",
        "requirements",
    )
}
ALLOWED = {"/api/v1" + path for path in READS}


def audit(c, uid, action, key, now):
    c.execute(
        """INSERT INTO audit_events(id,actor_id,event_type,entity_type,entity_id,occurred_at)
    VALUES(?,?,?,'AgentCredential',?,?)""",
        (str(uuid4()), uid, action, key, now),
    )


def issue(c, user, session, name, scope, minutes):
    now = datetime.now(UTC)
    parent = _token_hash(session)
    row = c.execute(
        """SELECT expires_at FROM auth_sessions WHERE token_hash=? AND user_id=?
                  AND revoked_at IS NULL AND expires_at>?""",
        (parent, user.id, now.isoformat()),
    ).fetchone()
    if not row:
        raise AuthenticationError()
    expires = min(now + timedelta(minutes=minutes), datetime.fromisoformat(row[0])).isoformat()
    key, token = str(uuid4()), PREFIX + secrets.token_urlsafe(32)
    c.execute(
        "INSERT INTO agent_credentials VALUES(?,?,?,?,?,?,?,NULL)",
        (key, name, _token_hash(token), parent, scope, now.isoformat(), expires),
    )
    audit(c, user.id, "agent.issued", key, now.isoformat())
    return dict(id=key, token=token, name=name, scope=scope, expires_at=expires)


def authenticate(c, token):
    now = datetime.now(UTC).isoformat()
    row = c.execute(
        """SELECT u.id,u.username,u.display_name,u.enabled,u.role,u.must_change_password,
        a.id AS credential_id,a.scope,a.name FROM agent_credentials a
        JOIN auth_sessions s ON s.token_hash=a.session_hash JOIN users u ON u.id=s.user_id
        WHERE a.token_hash=? AND a.revoked_at IS NULL AND s.revoked_at IS NULL
        AND a.expires_at>? AND s.expires_at>? AND u.enabled=1 AND u.must_change_password=0""",
        (_token_hash(token), now, now),
    ).fetchone()
    if not row:
        raise AuthenticationError()
    return _user(row), row


def revoke(c, user, key):
    now = datetime.now(UTC).isoformat()
    changed = c.execute(
        """UPDATE agent_credentials SET revoked_at=? WHERE id=?
        AND revoked_at IS NULL AND session_hash IN (SELECT token_hash FROM auth_sessions WHERE user_id=?)""",
        (now, key, user.id),
    )
    if not changed.rowcount:
        raise NotFound()
    audit(c, user.id, "agent.revoked", key, now)


def propose(changes, manifests, agent, intent, payload):
    c = changes.c
    key, op = agent["credential_id"], intent["operation_id"]
    old = c.execute(
        "SELECT * FROM agent_proposals WHERE credential_id=? AND operation_id=?", (key, op)
    ).fetchone()
    if old:
        if old["fingerprint"] != digest(intent):
            raise Conflict("Operation ID reused with different proposal")
        return changes.detail(old["change_id"])
    rid = intent["revision_id"]
    evidence = observe(c, manifests, changes.user, rid, intent["require_pdf"])
    if evidence["evidence_token"] != intent["evidence_token"]:
        raise Conflict("Evidence changed. Inspect the revision again.")
    if not c.execute(
        "SELECT 1 FROM project_items WHERE project_id=? AND item_id=?",
        (intent["project_id"], evidence["revision"]["item_id"]),
    ).fetchone():
        raise NotFound()
    cid = changes.create(intent["kind"], payload)
    c.execute(
        "INSERT INTO agent_proposals VALUES(?,?,?,?,?)",
        (cid, key, op, digest(intent), intent["evidence_token"]),
    )
    event(
        c,
        cid,
        changes.user.id,
        "agent_draft",
        f"{agent['name']} ({key}) · evidence {intent['evidence_token']}",
    )
    return changes.detail(cid)
