"""Owner-managed delegations, coherent evidence and one explicit draft action."""

from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from forgepdm.api.v1.changes import Create, Details, service
from forgepdm.api.v1.routes import bearer_scheme, current_user
from forgepdm.application import delegation, evidence
from forgepdm.application.auth import AuthenticationError
from forgepdm.application.changes import Changes
from forgepdm.domain.entities import NotFound

router = APIRouter(prefix="/api/v1")


class Grant(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_. -]{0,63}$")
    minutes: int = Field(default=30, ge=1, le=480, strict=True)
    scope: Literal["read", "draft"] = "read"


class Proposal(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    operation_id: UUID
    project_id: UUID
    revision_id: UUID
    evidence_token: str = Field(pattern=r"^[0-9a-f]{64}$")
    require_pdf: bool = False
    kind: Literal["ECR", "ECO"]
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1, max_length=4000)
    solution: str = Field(default="", max_length=4000)


@router.get("/revisions/{revision_id}/evidence")
def observe(
    revision_id: UUID,
    request: Request,
    response: Response,
    require_pdf: bool = False,
    user=Depends(current_user),
):
    response.headers["Cache-Control"] = "no-store"
    with service(request, user) as s:
        return evidence.observe(
            s.c, request.app.state.manifest_service, user, str(revision_id), require_pdf
        )


@router.post("/agent-credentials", status_code=201)
def issue(
    data: Grant,
    request: Request,
    response: Response,
    user=Depends(current_user),
    bearer=Depends(bearer_scheme),
):
    response.headers["Cache-Control"] = "no-store"
    with request.app.state.database.transaction() as c:
        try:
            return delegation.issue(
                c, user, bearer.credentials, data.name, data.scope, data.minutes
            )
        except AuthenticationError as error:
            raise HTTPException(401, "Session expired") from error


@router.get("/agent-credentials")
def credentials(request: Request, response: Response, user=Depends(current_user)):
    response.headers["Cache-Control"] = "no-store"
    with request.app.state.database.connection() as c:
        return {
            "items": [
                dict(row)
                for row in c.execute(
                    """SELECT a.id,a.name,a.scope,a.created_at,a.expires_at,
            coalesce(a.revoked_at,s.revoked_at) AS revoked_at FROM agent_credentials a
            JOIN auth_sessions s ON s.token_hash=a.session_hash WHERE s.user_id=? ORDER BY a.created_at DESC""",
                    (user.id,),
                )
            ]
        }


@router.delete("/agent-credentials/{key}", status_code=204)
def revoke(key: UUID, request: Request, user=Depends(current_user)):
    with request.app.state.database.transaction() as c:
        try:
            delegation.revoke(c, user, str(key))
        except NotFound as error:
            raise HTTPException(404, "Credential unavailable") from error


@router.post("/agent-proposals", status_code=201)
def propose(data: Proposal, request: Request, bearer=Depends(bearer_scheme)):
    if not bearer:
        raise HTTPException(401, "Agent credential required")
    state = request.app.state
    with service(request, None, True) as s:
        try:
            user, agent = delegation.authenticate(s.c, bearer.credentials)
        except AuthenticationError as error:
            raise HTTPException(401, "Agent credential unavailable") from error
        if agent["scope"] != "draft":
            raise HTTPException(403, "Draft scope required")
        payload = Create(
            operation_id=data.operation_id,
            project_id=data.project_id,
            title=data.title,
            revision_ids=[data.revision_id],
            details=Details(
                description=data.description,
                solution=data.solution,
                template="engineering" if data.kind == "ECO" else "individual",
            ),
        )
        return delegation.propose(
            Changes(state, s.c, user),
            state.manifest_service,
            agent,
            data.model_dump(mode="json"),
            payload.model_dump(mode="json"),
        )
