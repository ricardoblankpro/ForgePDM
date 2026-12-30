"""Authenticated engineering change records and explicit workflow commands."""

import json
import sqlite3
from contextlib import contextmanager
from datetime import date
from io import BytesIO
from textwrap import wrap
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field

from forgepdm.api.v1.routes import current_user
from forgepdm.application.change_control import controlled, project_role, requires_order
from forgepdm.application.change_evidence import impact, rows
from forgepdm.application.changes import Changes, policy, set_policy
from forgepdm.domain.entities import Conflict, Forbidden, NotFound
from forgepdm.infrastructure.storage import StorageError

router = APIRouter(prefix="/api/v1")
Kind = Literal["change-requests", "change-orders"]
KIND = {"change-requests": "ECR", "change-orders": "ECO"}


class Data(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, str_max_length=4000)


class Details(Data):
    description: str = Field(min_length=1)
    solution: str = ""
    origin: Literal["engineering", "production", "quality", "supplier", "customer"] = "engineering"
    category: Literal["correction", "improvement", "cost", "safety", "obsolescence"] = "correction"
    priority: Literal["low", "normal", "high", "critical"] = "normal"
    due: date | None = None
    instructions: str = ""
    template: Literal["individual", "engineering", "engineering_manufacturing"] = "individual"
    reviewers: list[UUID] = Field(default_factory=list, max_length=2)
    cut_in: (
        Literal["immediate", "date", "serial", "order", "stock_exhausted", "not_applicable"] | None
    ) = None
    effective_value: str = ""
    manufacturing_owner: str = ""


class Create(Data):
    operation_id: UUID
    project_id: UUID
    title: str = Field(min_length=1, max_length=200)
    engineer_id: UUID | None = None
    details: Details
    request_ids: list[UUID] = Field(default_factory=list, max_length=100)
    revision_ids: list[UUID] = Field(default_factory=list, max_length=500)


class Command(Data):
    version: int = Field(ge=1)
    operation_id: UUID
    reason: str = ""


class Edit(Command):
    engineer_id: UUID
    title: str = Field(min_length=1, max_length=200)
    details: Details


class Decision(Command):
    decision: Literal[
        "review",
        "accept",
        "reject",
        "defer",
        "reopen",
        "start",
        "approve",
        "rework",
        "cancel",
        "rescope",
        "withdraw",
    ]


class ChangeObject(Command):
    source_id: UUID | None = None
    result_id: UUID | None = None
    replacement_id: UUID | None = None
    action: Literal[
        "affected",
        "revise",
        "introduce",
        "replace",
        "remove",
        "unchanged",
        "investigate",
        "obsolete",
    ]
    stock: Literal["use", "rework", "scrap", "return", "quarantine", "not_applicable"] | None = None
    instructions: str = ""


class Attachment(Command):
    model_config = ConfigDict(str_max_length=14000000)
    filename: str = Field(min_length=1, max_length=240, pattern=r"^[^/\\\x00-\x1f]+$")
    content: str = Field(max_length=13981016)


class Policy(Data):
    version: int = Field(ge=0)
    controlled: bool


@contextmanager
def service(request, user, write=False):
    state = request.app.state
    try:
        with state.database.transaction() if write else state.database.connection() as c:
            if not write:
                c.execute("BEGIN")
            yield Changes(state, c, user)
    except (NotFound, Forbidden) as exc:
        raise HTTPException(404, "Change or required access unavailable") from exc
    except Conflict as exc:
        raise HTTPException(409, str(exc)) from exc
    except sqlite3.IntegrityError as exc:
        raise HTTPException(409, "An object or request already belongs to another change") from exc
    except (StorageError, ValueError) as exc:
        raise HTTPException(422, "Check change inputs and file integrity") from exc


@router.get("/projects/{pid}/change-policy")
def options(pid: UUID, request: Request, user=Depends(current_user)):
    with service(request, user) as s:
        role = project_role(s.c, user, str(pid))
        return dict(
            **policy(s.c, str(pid)),
            role=role,
            members=rows(
                s.c,
                """SELECT u.id,u.display_name,u.username,m.role
            FROM project_memberships m JOIN users u ON u.id=m.user_id WHERE m.project_id=? AND u.enabled ORDER BY u.display_name""",
                str(pid),
            ),
        )


@router.put("/projects/{pid}/change-policy")
def configure(pid: UUID, data: Policy, request: Request, user=Depends(current_user)):
    with service(request, user, True) as s:
        return set_policy(s.c, user, str(pid), data.model_dump())


@router.get("/revisions/{rid}/changes")
def history(rid: UUID, request: Request, user=Depends(current_user)):
    with service(request, user) as s:
        records = s.search(rid=str(rid))
        return dict(
            revision_id=str(rid),
            controlled=controlled(s.c, str(rid)),
            release_via_order=requires_order(s.c, str(rid), "released"),
            items=records,
            projects=[
                r[0]
                for r in s.c.execute(
                    """SELECT p.project_id FROM project_items p JOIN item_revisions r ON r.item_id=p.item_id WHERE r.id=? AND
                (?='admin' OR EXISTS(SELECT 1 FROM project_memberships m WHERE m.project_id=p.project_id AND m.user_id=?))""",
                    (str(rid), user.role, user.id),
                )
            ],
            eligible=[
                o
                for o in records
                if o["kind"] == "ECO"
                and o["engineer_id"] == user.id
                and o["state"] in ("authorized", "in_work")
                and s.c.execute(
                    "SELECT 1 FROM change_objects WHERE change_id=? AND action='revise' AND source_id=? AND result_id IS NULL",
                    (o["id"], str(rid)),
                ).fetchone()
            ],
        )


@router.get("/revisions/{rid}/impact")
def dependencies(rid: UUID, request: Request, user=Depends(current_user)):
    with service(request, user) as s:
        return impact(s.c, s.auth, user, [str(rid)])


@router.get("/change-orders/{cid}/impact")
def affected(cid: UUID, request: Request, user=Depends(current_user)):
    with service(request, user) as s:
        return s.analysis(str(cid))


def notice_pdf(n):
    from reportlab.pdfgen.canvas import Canvas

    out = BytesIO()
    pdf = Canvas(out, pagesize=(595, 842))
    pdf.setTitle(n["number"])
    data = n["evidence"]
    settings = json.loads(data["details"])
    lines = [
        n["number"] + "   /   " + n["order"],
        data["title"],
        "Released " + n["released_at"] + " by " + n["released_by"],
        n["reason"],
        settings["description"],
        settings["instructions"],
        "Production cut-in: " + str(settings["cut_in"]) + " " + settings["effective_value"],
        "Responsible: " + settings["manufacturing_owner"],
    ]
    for obj in data["scope"]:
        labels = []
        for key in ("source_id", "result_id", "replacement_id"):
            if obj[key]:
                r = data["revisions"][obj[key]]["revision"]
                labels.append(r["number"] + "-" + r["label"] + " (" + r["id"] + ")")
        lines.extend(
            [
                " / ".join(labels),
                obj["action"] + "  |  " + obj["reason"],
                "Stock: " + obj["stock"] + " " + (obj["instructions"] or ""),
            ]
        )
    lines.extend(
        "Approved by " + a["reviewer_id"] + " on " + a["decided_at"] for a in n["approvals"]
    )
    y = 795
    for index, line in enumerate(lines):
        for part in wrap(line, 85):
            if y < 45:
                pdf.showPage()
                y = 795
            pdf.setFont("Helvetica-Bold" if index < 2 else "Helvetica", 14 if index < 2 else 10)
            pdf.drawString(36, y, part)
            y -= 16
        y -= 6
    pdf.save()
    return out.getvalue()


@router.get("/change-orders/{cid}/notice")
def notice(
    cid: UUID, request: Request, format: Literal["json", "pdf"] = "json", user=Depends(current_user)
):
    with service(request, user) as s:
        order = s.get(str(cid))
        if not order["notice"]:
            raise NotFound()
        n = json.loads(order["notice"])
        s.analysis(str(cid))
        for info in n["evidence"]["revisions"].values():
            for row in info["standards"]:
                s.auth.require_read_revision(user, row["revision_id"], s.c)
            for row in info["bom"] + info["materials"]:
                s.auth.require_read_revision(user, row["component_revision_id"], s.c)
            for row in info["references"]:
                s.auth.require_read_revision(user, row["target_revision_id"], s.c)
            for row in info["revision_descriptions"]:
                if row["material_revision_id"]:
                    s.auth.require_read_revision(user, row["material_revision_id"], s.c)
    if format == "pdf":
        return Response(
            notice_pdf(n),
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="{n["number"]}.pdf"'},
        )
    return n


@router.get("/changes/{cid}/attachments/{fid}")
def download(cid: UUID, fid: UUID, request: Request, user=Depends(current_user)):
    with service(request, user) as s:
        s.get(str(cid))
        f = s.c.execute(
            "SELECT f.* FROM files f JOIN change_attachments a ON a.file_id=f.id WHERE a.change_id=? AND f.id=?",
            (str(cid), str(fid)),
        ).fetchone()
        if not f:
            raise NotFound()
        return FileResponse(
            s.storage.verify(f["storage_key"], f["content_hash"], f["byte_size"]),
            filename=f["original_filename"],
            media_type="application/octet-stream",
            headers={"X-Content-Type-Options": "nosniff"},
        )


def register(kind):
    prefix = "/" + kind
    resource = APIRouter(prefix=prefix)

    @resource.get("")
    def search(request: Request, q: str = "", user=Depends(current_user)):
        with service(request, user) as s:
            return {"items": s.search(KIND[kind], q)}

    @resource.get("/{cid}")
    def detail(cid: UUID, request: Request, user=Depends(current_user)):
        with service(request, user) as s:
            item = s.detail(str(cid))
            if item["kind"] != KIND[kind]:
                raise NotFound()
            return item

    @resource.post("", status_code=201)
    def create(data: Create, request: Request, user=Depends(current_user)):
        with service(request, user, True) as s:
            return s.write(KIND[kind], None, "create", data.model_dump(mode="json"))

    def endpoint(action, model):
        def run(cid: UUID, data: model, request: Request, user=Depends(current_user)):
            with service(request, user, True) as s:
                return s.write(KIND[kind], str(cid), action, data.model_dump(mode="json"))

        resource.add_api_route(
            "/{cid}" + ("/" + action if action != "edit" else ""),
            run,
            methods=["PATCH" if action == "edit" else "POST"],
            name=kind + "_" + action,
        )

    for action, model in [
        ("edit", Edit),
        ("submit", Command),
        ("objects", ChangeObject),
        ("attachments", Attachment),
        ("decisions", Decision),
    ]:
        endpoint(action, model)
    if kind == "change-orders":
        endpoint("authorize", Command)
        endpoint("release", Command)
    router.include_router(resource)


register("change-orders")
register("change-requests")
