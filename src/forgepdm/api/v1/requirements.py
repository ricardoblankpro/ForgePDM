"""Revision-scoped requirements and independently versioned measurements."""

from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Path, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from forgepdm.api.v1.routes import current_user
from forgepdm.application import requirements
from forgepdm.domain.entities import Conflict, Forbidden, NotFound, User

router = APIRouter(prefix="/api/v1/revisions")
Code = Annotated[str, Path(pattern=r"^[A-Z][A-Z0-9_.-]{0,63}$")]
Number = Annotated[str, Field(pattern=r"^-?[0-9]{1,18}(\.[0-9]{1,12})?$")]
Text = Annotated[str, Field(min_length=1, max_length=2000)]
Counter = Annotated[int, Field(strict=True, ge=0)]


class Edit(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    checkout_id: UUID
    checkout_version: Counter


class Specification(Edit):
    expected_version: Counter
    kind: Literal["length", "mass", "force", "pressure", "angle", "temperature", "ratio"]
    unit: str = Field(min_length=1, max_length=8)
    minimum: Number | None = None
    maximum: Number | None = None
    nominal: Number | None = None
    source: Text
    rationale: Text
    method: Literal["inspection", "calculation", "measurement", "test"]


class Verification(Edit):
    requirement_id: UUID
    expected_sequence: Counter
    dataset_id: UUID
    file_id: UUID
    observed: Number
    unit: str = Field(min_length=1, max_length=8)
    evidence: Text


@router.get("/{revision_id}/requirements")
def read(
    request: Request,
    response: Response,
    revision_id: UUID,
    history: bool = False,
    user: User = Depends(current_user),
):
    response.headers["Cache-Control"] = "no-store"
    state = request.app.state
    try:
        with state.database.connection() as c:
            c.execute("BEGIN")
            state.authorization_service.require_read_revision(user, str(revision_id), c)
            return requirements.report(c, str(revision_id), history)
    except (Forbidden, NotFound) as error:
        raise HTTPException(404, "Requirements unavailable") from error


def _write(request, user, revision_id, code, body, operation):
    state = request.app.state
    rid = str(revision_id)
    try:
        with state.database.transaction() as c:
            state.authorization_service.require_edit_revision(user, rid, c)
            state.revision_service.require_checkout_token(
                user, rid, str(body.checkout_id), body.checkout_version, c
            )
            return operation(c, user, rid, code, body.model_dump(mode="json"))
    except (Forbidden, NotFound) as error:
        raise HTTPException(404, "Requirements unavailable") from error
    except Conflict as error:
        raise HTTPException(409, str(error)) from error
    except ValueError as error:
        raise HTTPException(422, str(error)) from error


@router.put("/{revision_id}/requirements/{code}", status_code=201)
def define(
    request: Request,
    revision_id: UUID,
    code: Code,
    body: Specification,
    user: User = Depends(current_user),
):
    return _write(request, user, revision_id, code, body, requirements.define)


@router.post("/{revision_id}/requirements/{code}/verifications", status_code=201)
def verify(
    request: Request,
    revision_id: UUID,
    code: Code,
    body: Verification,
    user: User = Depends(current_user),
):
    return _write(request, user, revision_id, code, body, requirements.verify)
