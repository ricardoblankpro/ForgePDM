"""Assembly Save As commands."""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from forgepdm.api.v1.routes import current_user
from forgepdm.application.save_as import save_as
from forgepdm.domain.entities import Conflict, Forbidden, NotFound, User

router = APIRouter(prefix="/api/v1/revisions/{revision_id}/save-as")


class CopySelection(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str | None = Field(default=None, min_length=1, max_length=200)
    duplicate_revision_ids: list[UUID] = Field(default_factory=list, max_length=1000)


class CopyConfirmation(CopySelection):
    plan_id: str = Field(pattern=r"^[0-9a-f]{64}$")


def _run(request, user, revision_id, body):
    state = request.app.state
    try:
        return save_as(
            state.database,
            state.file_storage,
            state.item_service,
            state.manifest_service,
            user,
            str(revision_id),
            **body.model_dump(mode="json"),
        )
    except (Forbidden, NotFound) as exc:
        raise HTTPException(404, "Assembly or copy inputs unavailable") from exc
    except Conflict as exc:
        raise HTTPException(409, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@router.post("/preview")
def preview(
    request: Request, revision_id: UUID, body: CopySelection, user: User = Depends(current_user)
):
    return _run(request, user, revision_id, body)


@router.post("")
def confirm(
    request: Request, revision_id: UUID, body: CopyConfirmation, user: User = Depends(current_user)
):
    return _run(request, user, revision_id, body)
