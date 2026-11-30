from typing import Annotated
from uuid import UUID

from fastapi import Depends
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.database import MediaRecord
from app.features.media.entities import Media


class FindMediaByIdReader:
    async def handle(
        self, db_session: AsyncSession, media_id: str, owner_id: str
    ) -> Media | None:
        try:
            media_uuid = UUID(media_id)
            owner_uuid = UUID(owner_id)
        except ValueError:
            return None

        statement = (
            select(MediaRecord)
            .where(MediaRecord.id == media_uuid)
            .where(MediaRecord.uploader_id == owner_uuid)
            .limit(1)
        )
        result = await db_session.exec(statement)
        record = result.first()

        return Media.from_db_record(record) if record is not None else None


FindMediaByIdReaderDep = Annotated[FindMediaByIdReader, Depends()]
