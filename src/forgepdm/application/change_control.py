"""Shared lifecycle fences. All callers use the same open write transaction."""

from datetime import UTC, datetime

from forgepdm.domain.entities import Conflict, Forbidden, NotFound


def controlled(c, rid):
    return bool(
        c.execute(
            """SELECT 1 FROM project_change_policy p JOIN project_items i
      ON p.project_id=i.project_id JOIN item_revisions r ON i.item_id=r.item_id
      WHERE r.id=? AND p.controlled LIMIT 1""",
            (rid,),
        ).fetchone()
    )


def project_role(c, user, pid):
    row = c.execute(
        """SELECT pm.role FROM projects p LEFT JOIN project_memberships pm
     ON pm.project_id=p.id AND pm.user_id=? WHERE p.id=?""",
        (user.id, pid),
    ).fetchone()
    if not row or (not row[0] and user.role != "admin"):
        raise NotFound("Change or project unavailable")
    return "owner" if user.role == "admin" else row[0]


def revision(c, rid):
    row = c.execute(
        """SELECT r.*,i.number,i.current_revision_id FROM item_revisions r
        JOIN items i ON i.id=r.item_id WHERE r.id=?""",
        (rid,),
    ).fetchone()
    if not row:
        raise NotFound("Revision unavailable")
    return dict(row)


def objects(c, cid):
    return [
        dict(r)
        for r in c.execute("SELECT * FROM change_objects WHERE change_id=? ORDER BY rowid", (cid,))
    ]


def readable(c, auth, user, cid):
    row = c.execute("SELECT * FROM engineering_changes WHERE id=?", (cid,)).fetchone()
    if not row:
        raise NotFound("Change unavailable")
    project_role(c, user, row["project_id"])
    for obj in objects(c, cid):
        for rid in (obj["source_id"], obj["result_id"], obj["replacement_id"]):
            if rid:
                auth.require_read_revision(user, rid, c)
    return dict(row)


def event(c, cid, actor, action, reason="", state=None):
    now = datetime.now(UTC).isoformat()
    c.execute(
        """UPDATE engineering_changes SET version=version+1,updated_at=?,
        state=coalesce(?,state) WHERE id=?""",
        (now, state, cid),
    )
    c.execute(
        """INSERT INTO change_events(change_id,actor_id,action,reason,occurred_at,version,state)
      SELECT id,?,?,?,?,version,state FROM engineering_changes WHERE id=?""",
        (actor, action, reason, now, cid),
    )


def requires_order(c, rid, target):
    r = revision(c, rid)
    linked = c.execute(
        """SELECT 1 FROM change_objects o JOIN engineering_changes e ON o.change_id=e.id
      WHERE e.kind='ECO' AND e.state NOT IN ('cancelled','released') AND o.active
      AND (o.result_id=? OR (o.source_id=? AND o.action='obsolete'))""",
        (rid, rid),
    ).fetchone()
    cancelled = c.execute(
        "SELECT 1 FROM change_objects o JOIN engineering_changes e ON o.change_id=e.id WHERE result_id=? AND e.state='cancelled'",
        (rid,),
    ).fetchone()
    return bool(
        linked or cancelled or ((target == "obsolete" or r["sequence"] > 1) and controlled(c, rid))
    )


def guard_lifecycle(c, rid, target):
    if requires_order(c, rid, target):
        raise Conflict("Use Release ECO in Engineering Changes for this revision")


def bind_revision(c, auth, user, source, result, order_id):
    row = c.execute(
        """SELECT change_id FROM change_objects o JOIN engineering_changes e ON e.id=o.change_id WHERE active AND action='revise' AND state IN ('authorized','in_work')
       AND source_id=? AND result_id IS NULL""",
        (source,),
    ).fetchone()
    if not order_id and not row and not controlled(c, source):
        return
    if not order_id or not row or row[0] != order_id:
        raise Conflict("Select an authorized ECO covering this exact source revision")
    order = readable(c, auth, user, order_id)
    if order["state"] not in ("authorized", "in_work") or order["engineer_id"] != user.id:
        raise Forbidden("Only the assigned engineer may implement an authorized ECO")
    c.execute(
        "UPDATE change_objects SET result_id=? WHERE change_id=? AND source_id=? AND active",
        (result, order_id, source),
    )
    event(c, order_id, user.id, "revision_created", result, "in_work")
