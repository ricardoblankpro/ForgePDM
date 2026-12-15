"""Atomic native CAD and drawing PDF upload/check-in contract."""

import json
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile

from forgepdm.api.v1.routes import current_user
from forgepdm.domain.entities import Conflict, Forbidden, NotFound, User
from forgepdm.infrastructure.storage import EmptyUpload, UploadTooLarge

router = APIRouter(prefix="/api/v1")


@router.get("/capabilities/native-drawings")
def capabilities(user: Annotated[User, Depends(current_user)]):
    return {"format": 1, "atomic_native_drawings": True, "guarded_native_publication": True}


@router.post("/revisions/{revision_id}/save-native-with-drawings")
@router.post("/revisions/{revision_id}/checkin-native-with-drawings")
def publish(
    revision_id: UUID,
    request: Request,
    user: Annotated[User, Depends(current_user)],
    file: Annotated[UploadFile, File()],
    operation_id: Annotated[UUID, Form()],
    expected_checkout_id: Annotated[UUID, Form()],
    expected_checkout_version: Annotated[int, Form(ge=1)],
    content_hash: Annotated[str, Form(pattern=r"^[0-9a-f]{64}$")],
    byte_size: Annotated[int, Form(gt=0)],
    drawing_pages_json: Annotated[str, Form(max_length=65536)],
    references_json: Annotated[str, Form(max_length=10_000_000)] = "[]",
    change_note: Annotated[str, Form(max_length=2000)] = "",
    expected_baseline_json: Annotated[str | None, Form(max_length=256)] = None,
    automatic_bom_json: Annotated[str | None, Form(max_length=5_000_000)] = None,
):
    try:
        return request.app.state.checkin_service.check_in_bundle(
            user=user,
            revision_id=str(revision_id),
            operation_id=str(operation_id),
            expected_checkout_id=str(expected_checkout_id),
            expected_checkout_version=expected_checkout_version,
            expected_baseline=json.loads(expected_baseline_json)
            if expected_baseline_json is not None
            else None,
            content_hash=content_hash,
            byte_size=byte_size,
            filename="model.FCStd",
            media_type="application/octet-stream",
            bundle_source=file.file,
            drawing_pages=json.loads(drawing_pages_json),
            references=json.loads(references_json),
            change_note=change_note,
            keep_checkout=request.url.path.endswith("/save-native-with-drawings"),
            bom_candidate=json.loads(automatic_bom_json) if automatic_bom_json else None,
        )
    except NotFound as error:
        raise HTTPException(404, str(error)) from error
    except Forbidden as error:
        raise HTTPException(403, str(error)) from error
    except Conflict as error:
        raise HTTPException(409, str(error)) from error
    except UploadTooLarge as error:
        raise HTTPException(413, str(error)) from error
    except (ValueError, TypeError, EmptyUpload) as error:
        raise HTTPException(422, str(error)) from error
    finally:
        file.file.close()
