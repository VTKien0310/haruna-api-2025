from typing import Annotated
from uuid import UUID

from fastapi import Depends
from sqlalchemy import and_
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
from app.features.pto.entities import PtoAffectEntryType, PtoTransactionEntry

_ENTRY_RECORDS = (
    (PtoAffectEntryType.CHECK_IN, CheckInEntryRecord),
    (PtoAffectEntryType.TIME_OFF, TimeOffEntryRecord),
    (PtoAffectEntryType.REMOTE_WORK, RemoteWorkEntryRecord),
    (PtoAffectEntryType.WORK_TIME, WorkTimeEntryRecord),
    (PtoAffectEntryType.LEAVE_WORK, LeaveWorkEntryRecord),
    (PtoAffectEntryType.MISS_CHECK_IN, MissCheckInEntryRecord),
)


class FindPtoTransactionEntryDatesByBankReader:
    """Maps each transaction of a bank to the attendance entry it belongs to."""

    async def handle(
        self, db_session: AsyncSession, bank_id: str
    ) -> dict[str, PtoTransactionEntry]:
        statement = select(
            PtoTransactionRecord.id,
            PtoAffectEntryRecord.id,
            PtoAffectEntryRecord.entry_type,
            CheckInEntryRecord.date,
            TimeOffEntryRecord.date,
            TimeOffEntryRecord.type,
            RemoteWorkEntryRecord.date,
            WorkTimeEntryRecord.date,
            WorkTimeEntryRecord.time,
            LeaveWorkEntryRecord.date,
            LeaveWorkEntryRecord.start,
            LeaveWorkEntryRecord.end,
            MissCheckInEntryRecord.date,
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
        entries: dict[str, PtoTransactionEntry] = {}
        for (
            transaction_id,
            affect_entry_id,
            entry_type,
            check_in_date,
            time_off_date,
            time_off_type,
            remote_work_date,
            work_time_date,
            work_time_shift,
            leave_work_date,
            leave_work_start,
            leave_work_end,
            miss_check_in_date,
        ) in result.all():
            entry_date = (
                check_in_date
                or time_off_date
                or remote_work_date
                or work_time_date
                or leave_work_date
                or miss_check_in_date
            )
            if entry_date is None or entry_type is None:
                continue
            entries[str(transaction_id)] = PtoTransactionEntry(
                affect_entry_id=str(affect_entry_id),
                entry_type=PtoAffectEntryType(entry_type),
                date=entry_date,
                period=time_off_type if time_off_type is not None else work_time_shift,
                start=leave_work_start,
                end=leave_work_end,
            )
        return entries


FindPtoTransactionEntryDatesByBankReaderDep = Annotated[
    FindPtoTransactionEntryDatesByBankReader, Depends()
]
