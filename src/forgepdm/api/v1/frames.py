"""Frame publication and immutable member manifest endpoints."""

import json
from typing import Annotated
from uuid import UUID
from zipfile import BadZipFile

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from pydantic import BaseModel, Field, ValidationError

from forgepdm.api.v1.routes import current_user
from forgepdm.domain.entities import Conflict, Forbidden, NotFound, User
from forgepdm.infrastructure.storage import EmptyUpload, UploadTooLarge

router = APIRouter(prefix="/api/v1")


@router.get("/capabilities/frame-publications")
def capabilities(user: Annotated[User, Depends(current_user)]):
    return {
        "format": 1,
        "adapter": "0.2.1",
        "atomic_frame_members": True,
        "guarded_native_publication": True,
        "inherit_master_project": True,
        "atomic_member_checkouts": True,
        "rigid_member_grouping": True,
        "intent_versions": [1, 2, 3],
        "manifest_versions": [1, 2],
    }


class PreflightRequest(BaseModel):
    revision_ids: list[UUID] = Field(max_length=1000)


@router.post("/revisions/{revision_id}/frame-publication-preflight")
def preflight(
    revision_id: UUID,
    payload: PreflightRequest,
    request: Request,
    user: Annotated[User, Depends(current_user)],
):
    try:
        return request.app.state.frame_publication_service.preflight(
            user, str(revision_id), payload.revision_ids
        )
    except (NotFound, Forbidden, Conflict, ValueError) as error:
        raise HTTPException(
            404
            if isinstance(error, NotFound)
            else 403
            if isinstance(error, Forbidden)
            else 409
            if isinstance(error, Conflict)
            else 422,
            str(error),
        ) from error


@router.get("/datasets/{dataset_id}/frame-member-evidence")
def member_evidence(
    dataset_id: UUID, request: Request, user: Annotated[User, Depends(current_user)]
):
    with request.app.state.database.connection() as c:
        row = c.execute(
            "SELECT d.revision_id,e.evidence_json FROM datasets d LEFT JOIN frame_member_evidence e ON e.dataset_id=d.id WHERE d.id=?",
            (str(dataset_id),),
        ).fetchone()
        if row is None:
            raise HTTPException(404, "dataset not found")
        try:
            request.app.state.authorization_service.require_read_revision(user, row[0], c)
        except Forbidden as error:
            raise HTTPException(403, str(error)) from error
        return json.loads(row[1]) if row[1] else None


@router.get("/datasets/{dataset_id}/frame-members")
def manifest(dataset_id: UUID, request: Request, user: Annotated[User, Depends(current_user)]):
    try:
        return request.app.state.frame_publication_service.manifest(user, str(dataset_id))
    except (NotFound, Forbidden) as error:
        raise HTTPException(404 if isinstance(error, NotFound) else 403, str(error)) from error


@router.get("/revisions/{revision_id}/frame-publications/{operation_id}")
def status(
    revision_id: UUID,
    operation_id: UUID,
    request: Request,
    user: Annotated[User, Depends(current_user)],
):
    try:
        return request.app.state.frame_publication_service.status(
            user, str(revision_id), str(operation_id)
        )
    except (NotFound, Forbidden) as error:
        raise HTTPException(404 if isinstance(error, NotFound) else 403, str(error)) from error


@router.post("/revisions/{revision_id}/frame-publications")
def publish(
    revision_id: UUID,
    request: Request,
    user: Annotated[User, Depends(current_user)],
    file: Annotated[UploadFile, File()],
    intent_json: Annotated[str, Form(max_length=10_000_000)],
):
    try:
        return request.app.state.frame_publication_service.publish(
            user, str(revision_id), json.loads(intent_json), file.file
        )
    except (NotFound, Forbidden, Conflict) as error:
        raise HTTPException(
            404 if isinstance(error, NotFound) else 403 if isinstance(error, Forbidden) else 409,
            str(error),
        ) from error
    except UploadTooLarge as error:
        raise HTTPException(413, str(error)) from error
    except (ValueError, TypeError, EmptyUpload, BadZipFile, ValidationError) as error:
        raise HTTPException(422, str(error)) from error
    finally:
        file.file.close()
