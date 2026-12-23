from datetime import date, timedelta
from typing import Annotated

from fastapi import Depends

from app.features.attendance.entities import WorkdayExceptionTime
from app.features.pto.entities import PtoBank, PtoTransaction, PtoTransactionType
from app.features.pto.responses import PtoUsageForecastResponse, PtoUsageRate


class CalculatePtoUsageForecastService:
    def handle(
        self,
        bank: PtoBank,
        transactions: list[PtoTransaction],
        today: date,
        window_start: date,
        scheduled_shifts_by_date: dict[date, set[WorkdayExceptionTime]],
        entry_dates_by_transaction_id: dict[str, date] | None = None,
    ) -> PtoUsageForecastResponse:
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
        entry_dates = entry_dates_by_transaction_id or {}
        # Usage to date only counts leave dated on or before today; booked leave
        # for future dates is committed but not used yet.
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
        # Future booked leave is already deducted from the bank, so it still
        # reduces the remaining balance and the projection.
        remaining_balance = total_budget - committed
        per_workday = used / elapsed_workdays if elapsed_workdays else 0.0
        projected_year_end_balance = int(
            round(remaining_balance - per_workday * remaining_workdays)
        )
        on_track = projected_year_end_balance >= 0

        average_usage = self.__build_rate(per_workday, annual_workdays / 12)
        recommended_usage = None
        if not on_track:
            recommended_per_workday = (
                max(remaining_balance, 0) / remaining_workdays
                if remaining_workdays
                else 0.0
            )
            recommended_usage = self.__build_rate(
                recommended_per_workday, annual_workdays / 12
            )

        return PtoUsageForecastResponse(
            year=today.year,
            as_of=today,
            window_start=window_start,
            elapsed_workdays=elapsed_workdays,
            remaining_workdays=remaining_workdays,
            total_budget=total_budget,
            used=used,
            remaining_balance=remaining_balance,
            average_usage=average_usage,
            projected_year_end_balance=projected_year_end_balance,
            on_track=on_track,
            budget_exhausted=remaining_balance < 0,
            recommended_usage=recommended_usage,
        )

    @staticmethod
    def __net_usage(transactions: list[PtoTransaction]) -> int:
        return sum(
            transaction.value
            if transaction.type == PtoTransactionType.DECREASE
            else -transaction.value
            for transaction in transactions
        )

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

    @staticmethod
    def __build_rate(per_workday: float, monthly_workdays: float) -> PtoUsageRate:
        return PtoUsageRate(
            per_workday=round(per_workday, 2),
            per_week=round(per_workday * 5, 2),
            per_month=round(per_workday * monthly_workdays, 2),
        )


CalculatePtoUsageForecastServiceDep = Annotated[
    CalculatePtoUsageForecastService, Depends()
]
