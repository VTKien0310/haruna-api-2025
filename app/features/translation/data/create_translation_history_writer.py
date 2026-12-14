from typing import Annotated
from uuid import UUID

from fastapi import Depends
from sqlmodel.ext.asyncio.session import AsyncSession

from app.database import TranslationHistoryRecord


class CreateTranslationHistoryWriter:
    async def handle(
        self,
        db_session: AsyncSession,
        owner_id: str,
        source_language: str,
        target_language: str,
        source_text: str,
        translation: str,
    ) -> None:
        record = TranslationHistoryRecord(
            owner_id=UUID(owner_id),
            source_language=source_language,
            target_language=target_language,
            source_text=source_text,
            translation=translation,
        )
        db_session.add(record)
        await db_session.flush()


CreateTranslationHistoryWriterDep = Annotated[CreateTranslationHistoryWriter, Depends()]
