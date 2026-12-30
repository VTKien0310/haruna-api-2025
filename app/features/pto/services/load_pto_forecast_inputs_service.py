from dataclasses import dataclass
from datetime import date, timedelta
from typing import Annotated

from fastapi import Depends, status

from app.core import AppException
from app.database import DbSessionManagerDep
from app.features.attendance.data import FindWorkdayExceptionsByDatesReaderDep
from app.features.attendance.entities import WorkdayException, WorkdayExceptionTime
from app.features.attendance.services import (
    GetWorkdayExceptionTodayServiceDep,
    GetWorkingShiftsServiceDep,
)
from app.features.profile.data import FindProfileByUserIdReaderDep
from app.features.pto.data import (
    FindPtoBankByOwnerAndYearReadOnlyReaderDep,
    FindPtoTransactionEntryDatesByBankReaderDep,
    FindPtoTransactionsByBankReaderDep,
    PtoTransactionEntryView,
)
from app.features.pto.entities import PtoBank, PtoTransaction


@dataclass
class PtoForecastInputs:
    bank: PtoBank
    transactions: list[PtoTransaction]
    today: date
    window_start: date
    scheduled_shifts_by_date: dict[date, set[WorkdayExceptionTime]]
    entries_by_transaction_id: dict[str, PtoTransactionEntryView]


class LoadPtoForecastInputsService:
    def __init__(
        self,
        get_today_service: GetWorkdayExceptionTodayServiceDep,
        find_profile_reader: FindProfileByUserIdReaderDep,
        find_pto_bank_reader: FindPtoBankByOwnerAndYearReadOnlyReaderDep,
        find_pto_transactions_reader: FindPtoTransactionsByBankReaderDep,
        find_pto_transaction_entry_dates_reader: FindPtoTransactionEntryDatesByBankReaderDep,
        find_workday_exceptions_reader: FindWorkdayExceptionsByDatesReaderDep,
        get_working_shifts_service: GetWorkingShiftsServiceDep,
        db_session_manager: DbSessionManagerDep,
    ) -> None:
        self.__get_today_service = get_today_service
        self.__find_profile_reader = find_profile_reader
        self.__find_pto_bank_reader = find_pto_bank_reader
        self.__find_pto_transactions_reader = find_pto_transactions_reader
        self.__find_pto_transaction_entry_dates_reader = (
            find_pto_transaction_entry_dates_reader
        )
        self.__find_workday_exceptions_reader = find_workday_exceptions_reader
        self.__get_working_shifts_service = get_working_shifts_service
        self.__db_session_manager = db_session_manager

    async def handle(self, user_id: str) -> PtoForecastInputs:
        today = self.__get_today_service.handle()
        year_start = date(today.year, 1, 1)
        year_end = date(today.year, 12, 31)
        days = [
            year_start + timedelta(days=offset)
            for offset in range((year_end - year_start).days + 1)
        ]

        async with self.__db_session_manager.session() as db_session:
            profile = await self.__find_profile_reader.handle(db_session, user_id)
            if profile is None:
                raise AppException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    code="profile_not_found",
                    message="Profile not found",
                )

            bank = await self.__find_pto_bank_reader.handle(
                db_session, user_id, today.year
            )
            if bank is None:
                raise AppException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    code="pto_bank_not_found",
                    message="PTO bank not found",
                )

            transactions = await self.__find_pto_transactions_reader.handle(
                db_session, bank.id
            )
            entries_by_transaction_id = (
                await self.__find_pto_transaction_entry_dates_reader.handle(
                    db_session, bank.id
                )
            )
            exceptions = await self.__find_workday_exceptions_reader.handle(
                db_session, days
            )

        exceptions_by_date: dict[date, list[WorkdayException]] = {
            day: [] for day in days
        }
        for exception in exceptions:
            exceptions_by_date[exception.date].append(exception)

        scheduled_shifts_by_date = {
            day: self.__get_working_shifts_service.handle(day, exceptions_by_date[day])
            for day in days
        }
        window_start = max(year_start, profile.work_start_date)

        return PtoForecastInputs(
            bank=bank,
            transactions=transactions,
            today=today,
            window_start=window_start,
            scheduled_shifts_by_date=scheduled_shifts_by_date,
            entries_by_transaction_id=entries_by_transaction_id,
        )


LoadPtoForecastInputsServiceDep = Annotated[LoadPtoForecastInputsService, Depends()]
