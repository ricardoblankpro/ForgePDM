"""Offline release review with explicit revision-to-Item and unit mappings."""

from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field, field_validator

from forgepdm.api.v1.routes import current_user, optional_language
from forgepdm.application.erp_preview import preview
from forgepdm.domain.entities import Conflict, Forbidden, NotFound, User

router = APIRouter(prefix="/api/v1/revisions")


class Mapping(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    revision_id: UUID
    item_code: str | None = Field(default=None, max_length=140)
    source_uom: str | None = Field(default=None, max_length=64)
    uom: str | None = Field(default=None, max_length=64)
    conversion_factor: str | None = Field(default=None, pattern=r"^[0-9]{1,18}(\.[0-9]{1,18})?$")

    @field_validator("conversion_factor")
    @classmethod
    def validate_factor(cls, value):
        if value is not None and Decimal(value) <= 0:
            raise ValueError("Conversion factor must be positive")
        return value


class PreviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    bom_token: str = Field(pattern=r"^[0-9a-f]{64}$")
    mappings: list[Mapping] = Field(max_length=10000)


@router.post("/{revision_id}/erp-preview")
def erp_preview(
    revision_id: UUID,
    body: PreviewRequest,
    request: Request,
    response: Response,
    language: str | None = Depends(optional_language),
    user: User = Depends(current_user),
):
    state = request.app.state
    response.headers["Cache-Control"] = "no-store"
    try:
        return preview(
            state.database,
            state.authorization_service,
            user,
            str(revision_id),
            body.bom_token,
            [m.model_dump(mode="json") for m in body.mappings],
            language,
        )
    except (Forbidden, NotFound) as error:
        raise HTTPException(404, "BOM unavailable") from error
    except Conflict as error:
        raise HTTPException(409, str(error)) from error
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
