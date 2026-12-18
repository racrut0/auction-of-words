from io import BytesIO
from uuid import uuid4

from PIL import Image, ImageOps, UnidentifiedImageError
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ServiceError
from app.models.avatar import UserAvatar


MAX_AVATAR_BYTES = 5 * 1024 * 1024


async def avatar_url(session: AsyncSession, user_id: int | None) -> str | None:
    if user_id is None:
        return None
    version = await session.scalar(select(UserAvatar.version).where(UserAvatar.user_id == user_id))
    return f"/api/avatars/{version}" if version else None


def resize_avatar(data: bytes) -> bytes:
    try:
        with Image.open(BytesIO(data), formats=["JPEG", "PNG", "WEBP"]) as image:
            if image.width * image.height > 24_000_000:
                raise ServiceError("Уменьшите разрешение фотографии", 413)
            photo = ImageOps.fit(ImageOps.exif_transpose(image).convert("RGB"), (192, 192))
            output = BytesIO()
            photo.save(output, format="WEBP", quality=86)
            return output.getvalue()
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError) as error:
        raise ServiceError("Выберите корректное изображение JPG, PNG или WebP", 400) from error


async def store_avatar(session: AsyncSession, user_id: int, image: bytes) -> str:
    version = uuid4()
    entry = insert(UserAvatar).values(user_id=user_id, version=version, image=image)
    await session.execute(entry.on_conflict_do_update(
        index_elements=[UserAvatar.user_id], set_={"version": entry.excluded.version, "image": entry.excluded.image},
    ))
    await session.commit()
    return f"/api/avatars/{version}"
