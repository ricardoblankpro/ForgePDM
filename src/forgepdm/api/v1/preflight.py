"""Advisory release checks for an exact readable revision."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response

from forgepdm.api.v1.routes import current_user, get_manifest_service
from forgepdm.application.manifests import ManifestService
from forgepdm.application.preflight import evaluate
from forgepdm.domain.entities import Forbidden, NotFound, User

router = APIRouter(prefix="/api/v1/revisions")


@router.get("/{revision_id}/release-preflight")
def release_preflight(
    revision_id: UUID,
    response: Response,
    user: Annotated[User, Depends(current_user)],
    manifests: Annotated[ManifestService, Depends(get_manifest_service)],
    require_pdf: bool = False,
):
    response.headers["Cache-Control"] = "no-store"
    try:
        return evaluate(manifests, user, str(revision_id), require_pdf)
    except (Forbidden, NotFound) as error:
        raise HTTPException(404, "Release preflight is unavailable") from error
