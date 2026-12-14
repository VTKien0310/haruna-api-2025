import asyncio
from typing import Annotated

from fastapi import APIRouter, Depends, Path, status

from app.core import AppException, error_response
from app.features.authentication.guards import (
    AuthenticatedGuardDep,
    CurrentAuthenticatedUserDep,
)
from app.features.media.requests import CreateThumbnailRequest
from app.features.media.responses import CreateThumbnailResponse
from app.features.media.services import (
    CreateMediaThumbnailService,
    GetMediaByIdServiceDep,
)

router = APIRouter(
    prefix="/medias", tags=["medias"], dependencies=[AuthenticatedGuardDep]
)


@router.post(
    "/videos",
    summary="POST /api/medias/videos",
    description=(
        "Reserved for creating a video media record. The handler is not implemented and returns no body.\n\n"
        "Auth: bearer token via AuthenticatedGuardDep.\n\n"
        "Responses:\n"
        "- 200: empty body\n"
        "- 401: unauthorized when the bearer token is missing or rejected\n"
    ),
)
async def create_video_media() -> None:
    pass


@router.post(
    "/{media_id}/thumbnails",
    summary="POST /api/medias/{media_id}/thumbnails",
    description=(
        "Return a short-lived signed URL for a JPEG thumbnail of the media. "
        "The URL grants temporary read access to the resized object.\n\n"
        "Auth: bearer token via AuthenticatedGuardDep. Only media uploaded by the caller is accessible.\n\n"
        "Path: media_id selects the caller's media. Body: width and height in pixels, both greater than 0. "
        "An existing thumbnail of that size is reused; otherwise one is generated.\n\n"
        "Responses:\n"
        "- 200: thumbnail_signed_url\n"
        "- 401: unauthorized when the bearer token is missing or rejected\n"
        "- 404: media_not_found when the id is malformed, missing, or not owned by the caller\n"
        "- 422: validation_error when width or height is missing or not a positive integer\n"
    ),
    responses={
        status.HTTP_404_NOT_FOUND: error_response(
            "The media id is malformed, no media exists, or the caller is not its uploader "
            "(media_not_found).",
            "media_not_found",
        ),
    },
)
async def create_thumbnail(
    media_id: Annotated[str, Path(description="ID of the media file")],
    request: CreateThumbnailRequest,
    user: CurrentAuthenticatedUserDep,
    get_media_service: GetMediaByIdServiceDep,
    create_thumbnail_service: Annotated[CreateMediaThumbnailService, Depends()],
) -> CreateThumbnailResponse:
    media = await get_media_service.handle(media_id, user.id)
    if media is None:
        raise AppException(
            status_code=status.HTTP_404_NOT_FOUND,
            code="media_not_found",
            message=f"Media with ID '{media_id}' not found",
        )

    thumbnail_signed_url = await asyncio.to_thread(
        create_thumbnail_service.handle, media, request.width, request.height
    )
    return CreateThumbnailResponse(thumbnail_signed_url=thumbnail_signed_url)
