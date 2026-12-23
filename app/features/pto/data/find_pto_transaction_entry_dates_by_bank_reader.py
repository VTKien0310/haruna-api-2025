from datetime import date
from typing import Annotated
from uuid import UUID

from fastapi import Depends
from sqlalchemy import and_, func
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.database import (
    CheckInEntryRecord,
    LeaveWorkEntryRecord,
    MissCheckInEntryRecord,
    PtoAffectEntryRecord,
    PtoTransactionRecord,
    RemoteWorkEntryRecord,
    TimeOffEntryRecord,
    WorkTimeEntryRecord,
)
from app.features.pto.entities import PtoAffectEntryType

_ENTRY_RECORDS = (
    (PtoAffectEntryType.CHECK_IN, CheckInEntryRecord),
    (PtoAffectEntryType.TIME_OFF, TimeOffEntryRecord),
    (PtoAffectEntryType.REMOTE_WORK, RemoteWorkEntryRecord),
    (PtoAffectEntryType.WORK_TIME, WorkTimeEntryRecord),
    (PtoAffectEntryType.LEAVE_WORK, LeaveWorkEntryRecord),
    (PtoAffectEntryType.MISS_CHECK_IN, MissCheckInEntryRecord),
)


class FindPtoTransactionEntryDatesByBankReader:
    """Maps each transaction of a bank to the date of the attendance entry it belongs to."""

    async def handle(self, db_session: AsyncSession, bank_id: str) -> dict[str, date]:
        statement = select(
            PtoTransactionRecord.id,
            func.coalesce(*(record.date for _, record in _ENTRY_RECORDS)),
        ).join(
            PtoAffectEntryRecord,
            PtoTransactionRecord.entry_id == PtoAffectEntryRecord.id,
        )
        for entry_type, record in _ENTRY_RECORDS:
            statement = statement.outerjoin(
                record,
                and_(
                    PtoAffectEntryRecord.entry_id == record.id,
                    PtoAffectEntryRecord.entry_type == entry_type.value,
                ),
            )
        statement = statement.where(PtoTransactionRecord.pto_bank_id == UUID(bank_id))

        result = await db_session.exec(statement)
        return {
            str(transaction_id): entry_date
            for transaction_id, entry_date in result.all()
            if entry_date is not None
        }


FindPtoTransactionEntryDatesByBankReaderDep = Annotated[
    FindPtoTransactionEntryDatesByBankReader, Depends()
]
