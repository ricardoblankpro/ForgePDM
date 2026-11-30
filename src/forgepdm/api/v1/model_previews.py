"""Authenticated exact-snapshot 3D derivatives."""

import json
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse
from starlette.concurrency import run_in_threadpool

from forgepdm.application.model_previews import MAX_BYTES, PROFILE
from forgepdm.domain.entities import Conflict, Forbidden, NotFound

from .routes import current_user

router = APIRouter(prefix="/api/v1", tags=["model-previews"])


@router.get("/capabilities/model-previews")
def capabilities(user=Depends(current_user)):
    return dict(profile=PROFILE, max_bytes=MAX_BYTES)


@router.post("/files/{file_id}/model-preview", status_code=201)
async def attach(file_id: UUID, request: Request, user=Depends(current_user)):
    total = 0
    receive = request._receive

    async def bounded_receive():
        nonlocal total
        message = await receive()
        total += len(message.get("body", b""))
        if total > MAX_BYTES + 3 * 1024 * 1024:
            raise HTTPException(413, "Model preview request too large")
        return message

    request._receive = bounded_receive
    try:
        async with request.form(max_files=1, max_fields=2, max_part_size=2 * 1024 * 1024) as form:
            upload = form["glb"]
            raw = await upload.read(MAX_BYTES + 1)
            return await run_in_threadpool(
                request.app.state.model_preview_service.attach,
                user,
                str(file_id),
                form["source_content_hash"],
                raw,
                json.loads(form["manifest"]),
            )
    except (NotFound, Forbidden) as error:
        raise HTTPException(404, "Preview unavailable") from error
    except Conflict as error:
        raise HTTPException(409, str(error)) from error
    except (ValueError, KeyError, TypeError, AttributeError) as error:
        raise HTTPException(422, "Invalid model preview") from error


@router.get("/files/{file_id}/model-preview")
@router.get("/files/{file_id}/model-preview/content")
def get(file_id: UUID, request: Request, user=Depends(current_user)):
    try:
        path, metadata = request.app.state.model_preview_service.get(user, str(file_id))
    except (NotFound, Forbidden) as error:
        raise HTTPException(404, "Preview unavailable") from error
    if request.url.path.endswith("/content"):
        return FileResponse(
            path,
            media_type="model/gltf-binary",
            headers={
                "Cache-Control": "private, no-store",
                "X-Content-Type-Options": "nosniff",
                "X-ForgePDM-Source-Hash": metadata["source_content_hash"],
                "X-Content-SHA256": metadata["content_hash"],
            },
        )
    return metadata
