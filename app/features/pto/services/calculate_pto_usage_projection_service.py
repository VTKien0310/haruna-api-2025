from dataclasses import dataclass
from datetime import date, timedelta
from typing import Annotated

from fastapi import Depends

from app.features.attendance.entities import TimeOffType, WorkdayExceptionTime
from app.features.pto.constants import SHIFT_MINUTES
from app.features.pto.data import PtoTransactionEntryView
from app.features.pto.entities import (
    PtoAffectEntryType,
    PtoBank,
    PtoTransaction,
    PtoTransactionType,
)


@dataclass
class PtoUsageProjection:
    year: int
    as_of: date
    window_start: date
    elapsed_workdays: float
    remaining_workdays: float
    projectable_workdays: float
    monthly_workdays: float
    total_budget: int
    used: int
    remaining_balance: int
    average_per_workday: float
    projected_year_end_balance: int


@dataclass
class PtoForecastRate:
    per_workday: float
    per_week: float
    per_month: float


class CalculatePtoUsageProjectionService:
    def handle(
        self,
        bank: PtoBank,
        transactions: list[PtoTransaction],
        today: date,
        window_start: date,
        scheduled_shifts_by_date: dict[date, set[WorkdayExceptionTime]],
        entries_by_transaction_id: dict[str, PtoTransactionEntryView] | None = None,
    ) -> PtoUsageProjection:
        year_start = date(today.year, 1, 1)
        year_end = date(today.year, 12, 31)
        window_start = max(year_start, window_start)

        elapsed_workdays = self.__count_workdays(
            window_start,
            today - timedelta(days=1),
            scheduled_shifts_by_date,
        )
        remaining_workdays = self.__count_workdays(
            max(today, window_start), year_end, scheduled_shifts_by_date
        )
        annual_workdays = self.__count_workdays(
            year_start, year_end, scheduled_shifts_by_date
        )

        committed = self.__net_usage(transactions)
        entries = entries_by_transaction_id or {}
        entry_dates = {
            transaction_id: entry.date for transaction_id, entry in entries.items()
        }
        used = self.__net_usage(
            [
                transaction
                for transaction in transactions
                if entry_dates.get(transaction.id, today) <= today
            ]
        )
        total_budget = (
            bank.original_annual_balance
            + bank.original_seniority_balance
            + bank.original_extended_balance
        )
        remaining_balance = total_budget - committed
        projectable_workdays = self.__count_unbooked_workdays(
            max(today, window_start),
            year_end,
            scheduled_shifts_by_date,
            self.__booked_minutes_by_shift(transactions, entries),
        )
        average_per_workday = used / elapsed_workdays if elapsed_workdays else 0.0
        projected_year_end_balance = int(
            round(remaining_balance - average_per_workday * projectable_workdays)
        )

        return PtoUsageProjection(
            year=today.year,
            as_of=today,
            window_start=window_start,
            elapsed_workdays=elapsed_workdays,
            remaining_workdays=remaining_workdays,
            projectable_workdays=projectable_workdays,
            monthly_workdays=annual_workdays / 12,
            total_budget=total_budget,
            used=used,
            remaining_balance=remaining_balance,
            average_per_workday=average_per_workday,
            projected_year_end_balance=projected_year_end_balance,
        )

    @staticmethod
    def __net_usage(transactions: list[PtoTransaction]) -> int:
        return sum(
            transaction.value
            if transaction.type == PtoTransactionType.DECREASE
            else -transaction.value
            for transaction in transactions
        )

    @classmethod
    def __booked_minutes_by_shift(
        cls,
        transactions: list[PtoTransaction],
        entries: dict[str, PtoTransactionEntryView],
    ) -> dict[date, dict[WorkdayExceptionTime, float]]:
        net_by_affect_entry: dict[str, int] = {}
        entry_by_affect_entry: dict[str, PtoTransactionEntryView] = {}
        for transaction in transactions:
            entry = entries.get(transaction.id)
            if entry is None or entry.entry_type not in (
                PtoAffectEntryType.TIME_OFF,
                PtoAffectEntryType.LEAVE_WORK,
            ):
                continue
            sign = 1 if transaction.type == PtoTransactionType.DECREASE else -1
            net_by_affect_entry[entry.affect_entry_id] = (
                net_by_affect_entry.get(entry.affect_entry_id, 0)
                + sign * transaction.value
            )
            entry_by_affect_entry[entry.affect_entry_id] = entry

        booked: dict[date, dict[WorkdayExceptionTime, float]] = {}
        for affect_entry_id, net in net_by_affect_entry.items():
            if net <= 0:
                continue
            entry = entry_by_affect_entry[affect_entry_id]
            day = booked.setdefault(entry.date, {})
            for shift, minutes in cls.__shift_coverage_minutes(entry).items():
                day[shift] = day.get(shift, 0.0) + minutes
        return booked

    @staticmethod
    def __shift_coverage_minutes(
        entry: PtoTransactionEntryView,
    ) -> dict[WorkdayExceptionTime, float]:
        morning = WorkdayExceptionTime.MORNING
        afternoon = WorkdayExceptionTime.AFTERNOON
        intervals = {
            morning: (8 * 60, 12 * 60),
            afternoon: (13 * 60 + 30, 17 * 60 + 30),
        }
        if entry.entry_type == PtoAffectEntryType.TIME_OFF:
            if entry.period == TimeOffType.FULL_DAY:
                return {morning: SHIFT_MINUTES, afternoon: SHIFT_MINUTES}
            if entry.period in (TimeOffType.MORNING, TimeOffType.AFTERNOON):
                return {WorkdayExceptionTime(entry.period): SHIFT_MINUTES}
            return {}
        if entry.start is None or entry.end is None:
            return {}
        start = entry.start.hour * 60 + entry.start.minute
        end = entry.end.hour * 60 + entry.end.minute
        return {
            shift: max(min(end, shift_end) - max(start, shift_start), 0)
            for shift, (shift_start, shift_end) in intervals.items()
        }

    @staticmethod
    def __count_unbooked_workdays(
        start: date,
        end: date,
        scheduled_shifts_by_date: dict[date, set[WorkdayExceptionTime]],
        booked_minutes_by_shift: dict[date, dict[WorkdayExceptionTime, float]],
    ) -> float:
        if start > end:
            return 0.0

        workdays = 0.0
        current = start
        while current <= end:
            booked = booked_minutes_by_shift.get(current, {})
            for shift in scheduled_shifts_by_date.get(current, set()):
                unbooked = SHIFT_MINUTES - min(booked.get(shift, 0.0), SHIFT_MINUTES)
                workdays += unbooked / (2 * SHIFT_MINUTES)
            current += timedelta(days=1)
        return workdays

    @staticmethod
    def __count_workdays(
        start: date,
        end: date,
        scheduled_shifts_by_date: dict[date, set[WorkdayExceptionTime]],
    ) -> float:
        if start > end:
            return 0.0

        workdays = 0.0
        current = start
        while current <= end:
            workdays += len(scheduled_shifts_by_date.get(current, set())) * 0.5
            current += timedelta(days=1)
        return workdays


CalculatePtoUsageProjectionServiceDep = Annotated[
    CalculatePtoUsageProjectionService, Depends()
]
