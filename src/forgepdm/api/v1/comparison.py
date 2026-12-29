"""Side-by-side revision observations."""

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response

from forgepdm.api.v1.routes import current_user
from forgepdm.application.comparison import compare_revisions
from forgepdm.domain.entities import Conflict, Forbidden, NotFound, User

router = APIRouter(prefix="/api/v1")


@router.get("/revisions/{revision_id}/compare")
def compare(
    request: Request,
    response: Response,
    revision_id: UUID,
    other_revision_id: UUID,
    file_id: UUID | None = None,
    other_file_id: UUID | None = None,
    user: User = Depends(current_user),
):
    response.headers["Cache-Control"] = "no-store"
    try:
        return compare_revisions(
            request.app.state.database,
            request.app.state.authorization_service,
            user,
            str(revision_id),
            str(other_revision_id),
            str(file_id) if file_id else None,
            str(other_file_id) if other_file_id else None,
        )
    except (Forbidden, NotFound) as error:
        raise HTTPException(404, "Comparison input unavailable") from error
    except Conflict as error:
        raise HTTPException(409, str(error)) from error
