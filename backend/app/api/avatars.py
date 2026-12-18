import asyncio
from uuid import UUID

from fastapi import APIRouter, Request, Response
from sqlalchemy import select

from app.api.deps import CurrentUser, DbSession, LobbyIdentity
from app.core.errors import ServiceError
from app.models.avatar import UserAvatar
from app.schemas.profile import AvatarDto
from app.services import avatars, lobbies


router = APIRouter(prefix="/avatars", tags=["avatars"])


@router.put("/me", response_model=AvatarDto)
async def upload_photo(request: Request, user: CurrentUser, session: DbSession) -> AvatarDto:
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > avatars.MAX_AVATAR_BYTES:
            raise ServiceError("Фото должно быть не больше 5 МБ", 413)
        data.extend(chunk)
    photo = await asyncio.to_thread(avatars.resize_avatar, bytes(data))
    url = await avatars.store_avatar(session, user.id, photo)
    lobbies.update_avatar(LobbyIdentity(f"account:{user.id}", user.username, user.id), url)
    return AvatarDto(avatar_url=url)


@router.get("/{version}", response_class=Response)
async def read_photo(version: UUID, session: DbSession) -> Response:
    image = await session.scalar(select(UserAvatar.image).where(UserAvatar.version == version))
    if image is None:
        raise ServiceError("Фото не найдено", 404)
    return Response(image, media_type="image/webp", headers={
        "Cache-Control": "public, max-age=86400, immutable",
        "X-Content-Type-Options": "nosniff",
    })
