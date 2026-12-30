"""Transaction-scoped engineering change workflows and role checks."""

import base64
import hashlib
import json
from datetime import UTC, datetime
from io import BytesIO
from pathlib import Path
from uuid import uuid4

from forgepdm.application.change_control import (
    controlled,
    event,
    objects,
    project_role,
    readable,
    revision,
)
from forgepdm.application.change_evidence import (
    attachments,
    capture,
    impact,
    release_sequence,
    rows,
)
from forgepdm.domain.entities import Conflict, Forbidden, LifecycleState, NotFound, User


def require(condition, message="This transition is unavailable"):
    if not condition:
        raise Conflict(message)


def permit(condition):
    if not condition:
        raise Forbidden("This action requires an eligible change participant")


def now():
    return datetime.now(UTC).isoformat()


def actor(c, uid):
    row = c.execute(
        "SELECT id,username,display_name,enabled,role,must_change_password FROM users WHERE id=? AND enabled=1",
        (uid,),
    ).fetchone()
    require(row, "Assigned user unavailable")
    return User(**dict(row))


def policy(c, pid):
    row = c.execute(
        "SELECT version,controlled FROM project_change_policy WHERE project_id=?", (pid,)
    ).fetchone()
    return dict(row) if row else dict(version=0, controlled=0)


def set_policy(c, user, pid, data):
    permit(project_role(c, user, pid) == "owner")
    current = policy(c, pid)
    require(current["version"] == data["version"], "Policy changed. Refresh the project.")
    version = data["version"] + 1
    c.execute(
        "INSERT OR REPLACE INTO project_change_policy VALUES(?,?,?)",
        (pid, data["controlled"], version),
    )
    c.execute(
        "INSERT INTO change_policy_events VALUES(?,?,?,?,?)",
        (pid, version, data["controlled"], user.id, now()),
    )
    if data["controlled"] and not current["controlled"]:
        c.execute(
            """UPDATE engineering_changes SET controlled=1,version=version+1,state='draft' WHERE kind='ECO'
        AND state NOT IN ('released','cancelled') AND (project_id=? OR id IN (
        SELECT o.change_id FROM change_objects o JOIN item_revisions r ON r.id IN (o.source_id,o.result_id)
        JOIN project_items p ON p.item_id=r.item_id WHERE p.project_id=?))""",
            (pid, pid),
        )
    return policy(c, pid)


class Changes:
    def __init__(self, state, c, user):
        self.c = c
        self.auth = state.authorization_service
        self.revisions = state.revision_service
        self.storage = state.file_storage
        self.user = user

    def get(self, cid):
        return readable(self.c, self.auth, self.user, cid)

    def summary(self, row):
        item = dict(row)
        item.pop("notice")
        item.update(json.loads(item.pop("details")))
        item["pending_reviewer"] = None
        if row["state"] == "in_review":
            pending = self.c.execute(
                "SELECT reviewer_id FROM change_approvals WHERE change_id=? AND round=? AND decision IS NULL ORDER BY step LIMIT 1",
                (row["id"], row["round"]),
            ).fetchone()
            if pending:
                item["pending_reviewer"] = pending[0]
        return item

    def search(self, kind=None, query="", rid=None):
        if rid:
            self.auth.require_read_revision(self.user, rid, self.c)
        results = []
        for row in self.c.execute(
            """SELECT id,title,number FROM engineering_changes
          WHERE (? IS NULL OR kind=?) AND (? IS NULL OR id IN
          (SELECT change_id FROM change_objects WHERE source_id=? OR result_id=? OR replacement_id=?))
          ORDER BY updated_at DESC""",
            (kind, kind, rid, rid, rid, rid),
        ):
            if query.casefold() not in (row["number"] + " " + row["title"]).casefold():
                continue
            try:
                results.append(self.summary(self.get(row["id"])))
            except (NotFound, Forbidden):
                continue
        return results

    def detail(self, cid):
        order = self.get(cid)
        item = self.summary(order)
        c = self.c
        item["objects"] = objects(c, cid)
        for obj in item["objects"]:
            for key in ("source", "result", "replacement"):
                if obj[key + "_id"]:
                    obj[key] = revision(c, obj[key + "_id"])
        item["history"] = rows(c, "SELECT * FROM change_events WHERE change_id=? ORDER BY id", cid)
        item["approvals"] = rows(
            c, "SELECT * FROM change_approvals WHERE change_id=? ORDER BY round,step", cid
        )
        item["attachments"] = attachments(c, cid)
        item["related"] = []
        for row in c.execute(
            "SELECT request_id,order_id FROM change_links WHERE request_id=? OR order_id=?",
            (cid, cid),
        ):
            try:
                item["related"].append(self.summary(self.get(row[1] if row[0] == cid else row[0])))
            except (NotFound, Forbidden):
                continue
        item["role"] = project_role(c, self.user, order["project_id"])
        return item

    def analysis(self, cid):
        order = self.get(cid)
        if order["state"] == "released":
            frozen = json.loads(order["notice"])["evidence"]["impact"]
            for path in frozen["paths"]:
                for edge in path:
                    self.auth.require_read_revision(self.user, edge["parent_revision_id"], self.c)
            return frozen
        seeds = [o["source_id"] for o in objects(self.c, cid) if o["source_id"]]
        result = impact(self.c, self.auth, self.user, seeds)
        result["other_orders"] = [
            o["number"]
            for o in self.search("ECO")
            if o["id"] != cid
            and o["state"] not in ("released", "cancelled")
            and any(
                x["source_id"] in seeds or x["result_id"] in seeds for x in objects(self.c, o["id"])
            )
        ]
        return result

    def write(self, kind, cid, action, payload):
        c, user = self.c, self.user
        key = payload["operation_id"]
        digest = hashlib.sha256(
            json.dumps([kind, cid, action, payload], sort_keys=True).encode()
        ).hexdigest()
        previous = c.execute(
            "SELECT * FROM change_operations WHERE actor_id=? AND operation_id=?", (user.id, key)
        ).fetchone()
        if previous:
            require(
                previous["fingerprint"] == digest, "Operation ID already used with another intent"
            )
            return self.detail(previous["change_id"])
        if cid is None:
            cid = self.create(kind, payload)
        else:
            order = self.get(cid)
            require(
                order["kind"] == kind and order["version"] == payload["version"],
                "Record changed. Reload before acting.",
            )
            self.transition(order, action, payload)
        c.execute("INSERT INTO change_operations VALUES (?,?,?,?)", (user.id, key, digest, cid))
        return self.detail(cid)

    def create(self, kind, p):
        c = self.c
        pid = p["project_id"]
        role = project_role(c, self.user, pid)
        permit(kind == "ECR" or role in ("owner", "editor"))
        require(
            not c.execute("SELECT archived FROM projects WHERE id=?", (pid,)).fetchone()[0],
            "Project archived",
        )
        engineer = p.get("engineer_id") or self.user.id
        assigned = project_role(c, actor(c, engineer), pid)
        permit(kind == "ECR" or assigned != "viewer")
        n = (
            c.execute("SELECT count(*) FROM engineering_changes WHERE kind=?", (kind,)).fetchone()[
                0
            ]
            + 1
        )
        cid = str(uuid4())
        c.execute(
            """INSERT INTO engineering_changes(id,number,kind,project_id,title,details,state,version,
          created_by,engineer_id,controlled,created_at,updated_at) VALUES(?,?,?,?,?,?,'draft',0,?,?,?,?,?)""",
            (
                cid,
                f"{kind}-{n:06}",
                kind,
                pid,
                p["title"],
                json.dumps(p["details"]),
                self.user.id,
                engineer,
                policy(c, pid)["controlled"],
                now(),
                now(),
            ),
        )
        for rid in p.get("revision_ids", []):
            self.auth.require_read_revision(self.user, rid, c)
            rev = revision(c, rid)
            new = kind == "ECO" and rev["sequence"] == 1 and rev["lifecycle_state"] == "working"
            self.object(
                self.get(cid),
                dict(
                    source_id=None if new else rid,
                    result_id=rid if new else None,
                    action="affected" if kind == "ECR" else "introduce" if new else "revise",
                    reason=p["details"]["description"],
                ),
            )
        for request in p.get("request_ids", []):
            source = self.get(request)
            require(
                kind == "ECO"
                and source["kind"] == "ECR"
                and source["state"] == "accepted"
                and source["project_id"] == pid,
                "Select accepted requests from this project",
            )
            c.execute("INSERT INTO change_links VALUES (?,?)", (request, cid))
            event(c, request, self.user.id, "linked", f"ECO-{n:06}")
        event(c, cid, self.user.id, "created", p["details"]["description"])
        return cid

    def object(self, order, p):
        c = self.c
        cid = order["id"]
        source, result = p.get("source_id"), p.get("result_id")
        action = p["action"]
        replacement = p.get("replacement_id")
        require(bool(replacement) == (action == "replace"), "Choose an exact replacement revision")
        if replacement:
            self.auth.require_read_revision(self.user, replacement, c)
            require(
                replacement != source and revision(c, replacement)["lifecycle_state"] == "released",
                "Choose a different Released replacement",
            )
        require((order["kind"] == "ECR") == (action == "affected"), "Invalid change object type")
        require(
            (not source) == (action == "introduce")
            and (not result or action in ("introduce", "revise")),
            "Check source and result",
        )
        require(action != "introduce" or result, "Choose a new item")
        for rid in (source, result):
            if not rid:
                continue
            self.auth.require_read_revision(self.user, rid, c)
            if controlled(c, rid):
                c.execute("UPDATE engineering_changes SET controlled=1 WHERE id=?", (cid,))
        if action in ("revise", "obsolete"):
            self.auth.require_manage_revision(self.user, source, c)
        if source:
            before = revision(c, source)
            if action in ("revise", "obsolete"):
                require(before["lifecycle_state"] == "released", "Select a Released source")
        if result:
            after = revision(c, result)
            self.auth.require_manage_revision(self.user, result, c)
            require(
                after["lifecycle_state"] == "working" and after["current_revision_id"] == result,
                "Choose a current Working result",
            )
            if source:
                require(
                    before["item_id"] == after["item_id"]
                    and before["sequence"] + 1 == after["sequence"],
                    "Result must immediately follow its source",
                )
            else:
                require(after["sequence"] == 1, "Introduce requires revision A")
        existing = c.execute(
            "SELECT * FROM change_objects WHERE change_id=? AND (source_id=? OR result_id=?)",
            (cid, source, result),
        ).fetchone()
        if existing:
            require(
                existing["source_id"] == source
                and (not existing["result_id"] or existing["result_id"] == result),
                "Bound results cannot be removed",
            )
            if order["state"] != "draft":
                require(
                    existing["action"] == action
                    and existing["reason"] == p["reason"]
                    and existing["replacement_id"] == replacement,
                    "Return to Draft to change authorized scope",
                )
            c.execute(
                "UPDATE change_objects SET result_id=?,replacement_id=?,action=?,reason=?,stock=?,instructions=? WHERE id=?",
                (
                    result,
                    replacement,
                    action,
                    p["reason"],
                    p.get("stock"),
                    p.get("instructions"),
                    existing["id"],
                ),
            )
        else:
            require(
                order["state"] == "draft" or action in ("unchanged", "investigate"),
                "Return to Draft to expand the scope",
            )
            c.execute(
                "INSERT INTO change_objects(change_id,id,source_id,result_id,replacement_id,action,reason,stock,instructions) VALUES(?,?,?,?,?,?,?,?,?)",
                (
                    cid,
                    str(uuid4()),
                    source,
                    result,
                    replacement,
                    action,
                    p["reason"],
                    p.get("stock"),
                    p.get("instructions"),
                ),
            )

    def transition(self, o, action, p):
        c, u = self.c, self.user
        cid, state = o["id"], o["state"]
        role = project_role(c, u, o["project_id"])
        details = json.loads(o["details"])
        editor = role in ("owner", "editor")
        owner = role == "owner"
        author = u.id in (o["created_by"], o["engineer_id"])
        engineer = editor and u.id == o["engineer_id"]
        coordinator = owner or (editor and not o["controlled"])
        why = p.get("reason", "")
        if action == "decisions":
            action = p["decision"]
        if action in ("reject", "defer", "rework", "cancel", "reopen", "rescope", "accept"):
            require(why, "A decision reason is required")
        require(state not in ("released", "implemented", "cancelled", "rejected"))
        target = None
        if action in ("edit", "attachments", "objects"):
            permit(owner or (author and (editor or o["kind"] == "ECR")))
            require(
                state == "draft"
                or (o["kind"] == "ECO" and state in ("authorized", "in_work") and action != "edit")
            )
            if action == "edit":
                assigned = project_role(c, actor(c, p["engineer_id"]), o["project_id"])
                permit(o["kind"] == "ECR" or assigned != "viewer")
                c.execute(
                    "UPDATE engineering_changes SET title=?,details=?,engineer_id=? WHERE id=?",
                    (p["title"], json.dumps(p["details"]), p["engineer_id"], cid),
                )
            elif action == "objects":
                self.object(o, p)
                why = p["reason"]
            else:
                data = base64.b64decode(p["content"], validate=True)
                require(
                    data and len(data) <= 10 * 1024 * 1024,
                    "Attachment must be between 1 byte and 10 MiB",
                )
                blob = self.storage.stage(BytesIO(data))
                key = self.storage.promote(blob)
                fid = str(uuid4())
                c.execute(
                    "INSERT INTO files VALUES(?,?,?,?,?,?,?,?)",
                    (
                        fid,
                        blob.content_hash,
                        blob.byte_size,
                        "application/octet-stream",
                        Path(p["filename"]).name,
                        key,
                        u.id,
                        now(),
                    ),
                )
                c.execute("INSERT INTO change_attachments VALUES(?,?)", (cid, fid))
        elif o["kind"] == "ECR":
            routes = {
                "submit": ("draft", "submitted"),
                "review": ("submitted", "under_review"),
                "accept": ("under_review", "accepted"),
                "reject": ("under_review", "rejected"),
                "defer": ("under_review", "deferred"),
                "reopen": ("deferred", "submitted"),
            }
            require(action in routes and state == routes[action][0])
            permit((author or owner) if action == "submit" else editor)
            target = routes[action][1]
        elif action == "authorize":
            require(
                state == "draft" and objects(c, cid),
                "Add the affected revisions before authorization",
            )
            permit(coordinator)
            require(
                not o["controlled"] or details["template"] != "individual",
                "Controlled projects require independent review",
            )
            for project in c.execute(
                """SELECT DISTINCT p.project_id FROM change_objects o
                JOIN item_revisions r ON r.id IN (o.source_id,o.result_id)
                JOIN project_items i ON i.item_id=r.item_id
                JOIN project_change_policy p ON p.project_id=i.project_id
                WHERE o.change_id=? AND p.controlled AND o.action IN ('revise','introduce','obsolete')""",
                (cid,),
            ):
                permit(project_role(c, u, project[0]) == "owner")
            for obj in objects(c, cid):
                if obj["source_id"] and obj["action"] in ("revise", "obsolete"):
                    self.auth.require_manage_revision(u, obj["source_id"], c)
            target = "authorized"
        elif action == "start":
            permit(engineer)
            require(state == "authorized")
            target = "in_work"
        elif action == "rescope":
            permit(coordinator)
            require(state in ("authorized", "in_work"))
            target = "draft"
        elif action == "cancel":
            permit(coordinator or (state == "draft" and author))
            c.execute("UPDATE change_objects SET active=0 WHERE change_id=?", (cid,))
            for r in c.execute("SELECT request_id FROM change_links WHERE order_id=?", (cid,)):
                event(c, r[0], u.id, "order_cancelled", o["number"])
            c.execute("DELETE FROM change_links WHERE order_id=?", (cid,))
            target = "cancelled"
        elif action == "submit":
            permit(engineer)
            require(state in ("authorized", "in_work"))
            require(
                details["cut_in"]
                and (
                    details["cut_in"] in ("immediate", "stock_exhausted", "not_applicable")
                    or details["effective_value"]
                ),
                "Specify when production changes",
            )
            if details["cut_in"] == "date":
                from datetime import date

                date.fromisoformat(details["effective_value"])
            snapshot = capture(c, self.auth, u, o)
            self.verify_files(snapshot)
            reviewers = self.reviewers(o, snapshot)
            rnd = o["round"] + 1
            c.execute("UPDATE engineering_changes SET round=? WHERE id=?", (rnd, cid))
            c.execute(
                "INSERT INTO change_reviews VALUES(?,?,?,?,?)",
                (cid, rnd, json.dumps(snapshot), u.id, now()),
            )
            for index, uid in enumerate(reviewers):
                c.execute(
                    "INSERT INTO change_approvals(change_id,round,step,reviewer_id) VALUES(?,?,?,?)",
                    (cid, rnd, index + 1, uid),
                )
            target = "in_review"
        elif action in ("approve", "rework", "release"):
            releasing = action == "release"
            require(state == ("approved" if releasing else "in_review"))
            if releasing:
                permit(editor)
            else:
                permit(self.summary(o)["pending_reviewer"] == u.id)
            if action == "rework":
                target = "in_work"
            else:
                evidence = json.loads(
                    c.execute(
                        "SELECT evidence FROM change_reviews WHERE change_id=? AND round=?",
                        (cid, o["round"]),
                    ).fetchone()[0]
                )
                try:
                    current = capture(c, self.auth, u, o)
                    require(current == evidence, "Review inputs changed")
                    self.verify_files(current)
                    self.reviewers(o, evidence)
                except Conflict as exc:
                    event(c, cid, u.id, "invalidated", str(exc), "in_work")
                    return
                if releasing:
                    self.release(o, evidence, why)
                    target = "released"
                else:
                    target = "in_review"
            if not releasing:
                c.execute(
                    "UPDATE change_approvals SET decision=?,reason=?,decided_at=? WHERE change_id=? AND round=? AND reviewer_id=?",
                    (action, why, now(), cid, o["round"], u.id),
                )
                if action == "approve" and not self.summary(o)["pending_reviewer"]:
                    target = "approved"
        elif action == "withdraw":
            permit(engineer or owner)
            require(state in ("in_review", "approved") and why, "Give a reason for withdrawal")
            target = "in_work"
        else:
            raise Conflict("Unsupported change transition")
        event(c, cid, u.id, action, why, target)

    def verify_files(self, snapshot):
        ids = {row["id"] for row in snapshot["attachments"]}
        for info in snapshot["revisions"].values():
            ids.update(row["file_id"] for row in info["files"])
        for fid in ids:
            f = self.c.execute(
                "SELECT storage_key,content_hash,byte_size FROM files WHERE id=?", (fid,)
            ).fetchone()
            self.storage.verify(*f)

    def reviewers(self, o, evidence):
        details = json.loads(o["details"])
        ids = details["reviewers"]
        if details["template"] == "individual":
            require(not o["controlled"], "Select independent review")
            ids = [o["engineer_id"]]
        else:
            n = 2 if details["template"] == "engineering_manufacturing" else 1
            require(
                len(ids) == len(set(ids)) == n
                and not set(ids).intersection(evidence["contributors"]),
                "Select the required independent reviewers",
            )
        for uid in ids:
            reviewer = actor(self.c, uid)
            require(not reviewer.must_change_password, "Reviewer unavailable")
            readable(self.c, self.auth, reviewer, o["id"])
            for path in evidence["impact"]["paths"]:
                self.auth.require_read_revision(reviewer, path[-1]["parent_revision_id"], self.c)
        return ids

    def release(self, o, evidence, reason):
        c, u = self.c, self.user
        approvals = rows(
            c,
            "SELECT * FROM change_approvals WHERE change_id=? AND round=? ORDER BY step",
            o["id"],
            o["round"],
        )
        require(approvals and all(a["decision"] == "approve" for a in approvals))
        for rid in release_sequence(evidence):
            self.revisions._transition_in(c, u, rid, LifecycleState.RELEASED)
        for obj in evidence["scope"]:
            if obj["action"] == "obsolete":
                self.revisions._transition_in(c, u, obj["source_id"], LifecycleState.OBSOLETE)
        notice = dict(
            number=o["number"].replace("ECO", "ECN"),
            order=o["number"],
            released_at=now(),
            released_by=u.id,
            reason=reason or json.loads(o["details"])["description"],
            approvals=approvals,
            evidence=evidence,
        )
        c.execute(
            "UPDATE engineering_changes SET notice=? WHERE id=?", (json.dumps(notice), o["id"])
        )
        c.execute("UPDATE change_objects SET active=0 WHERE change_id=?", (o["id"],))
        for r in c.execute("SELECT request_id FROM change_links WHERE order_id=?", (o["id"],)):
            event(c, r[0], u.id, "implemented", o["number"], "implemented")
