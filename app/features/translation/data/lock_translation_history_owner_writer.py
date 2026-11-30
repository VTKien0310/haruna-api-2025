from typing import Annotated
from uuid import UUID

from fastapi import Depends
from sqlalchemy import func
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

_LOCK_NAMESPACE = 0x5452414E


class LockTranslationHistoryOwnerWriter:
    async def handle(self, db_session: AsyncSession, owner_id: str) -> None:
        if db_session.get_bind().dialect.name == "postgresql":
            await db_session.exec(
                select(
                    func.pg_advisory_xact_lock(
                        _LOCK_NAMESPACE,
                        func.hashtext(str(UUID(owner_id))),
                    )
                )
            )


LockTranslationHistoryOwnerWriterDep = Annotated[
    LockTranslationHistoryOwnerWriter, Depends()
]
