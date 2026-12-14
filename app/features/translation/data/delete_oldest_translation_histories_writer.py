from typing import Annotated
from uuid import UUID

from fastapi import Depends
from sqlalchemy import delete, func
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.database import TranslationHistoryRecord


class DeleteOldestTranslationHistoriesWriter:
    async def handle(
        self, db_session: AsyncSession, owner_id: str, keep_limit: int
    ) -> int:
        owner_uuid = UUID(owner_id)
        count_statement = select(func.count(TranslationHistoryRecord.id)).where(
            TranslationHistoryRecord.owner_id == owner_uuid
        )
        count_result = await db_session.exec(count_statement)
        row_count = count_result.one()
        excess = row_count - keep_limit + 1

        if excess <= 0:
            return 0

        ids_statement = (
            select(TranslationHistoryRecord.id)
            .where(TranslationHistoryRecord.owner_id == owner_uuid)
            .order_by(TranslationHistoryRecord.created_at, TranslationHistoryRecord.id)
            .limit(excess)
        )
        ids_result = await db_session.exec(ids_statement)
        ids_to_delete = ids_result.all()
        if not ids_to_delete:
            return 0

        delete_statement = (
            delete(TranslationHistoryRecord)
            .where(TranslationHistoryRecord.owner_id == owner_uuid)
            .where(TranslationHistoryRecord.id.in_(ids_to_delete))
        )
        await db_session.exec(delete_statement)
        await db_session.flush()

        return len(ids_to_delete)


DeleteOldestTranslationHistoriesWriterDep = Annotated[
    DeleteOldestTranslationHistoriesWriter, Depends()
]
