from dataclasses import dataclass
from decimal import Decimal, ROUND_DOWN
from datetime import date
from typing import Annotated

from fastapi import Depends

from app.features.attendance.entities import WorkdayExceptionTime
from app.features.pto.data import PtoTransactionEntryView
from app.features.pto.entities import PtoBank, PtoTransaction
from app.features.pto.services import (
    CalculatePtoUsageProjectionServiceDep,
    PtoForecastRate,
)


@dataclass
class PtoSavingsForecast:
    year: int
    as_of: date
    window_start: date
    elapsed_workdays: float
    remaining_workdays: float
    total_budget: int
    used: int
    remaining_balance: int
    average_usage: PtoForecastRate
    projected_year_end_balance: int
    target_balance: int
    on_track: bool
    target_reachable: bool
    budget_exhausted: bool
    recommended_usage: PtoForecastRate


class CalculatePtoSavingsForecastService:
    def __init__(
        self,
        calculate_projection_service: CalculatePtoUsageProjectionServiceDep,
    ) -> None:
        self.__calculate_projection_service = calculate_projection_service

    def handle(
        self,
        bank: PtoBank,
        transactions: list[PtoTransaction],
        today: date,
        window_start: date,
        scheduled_shifts_by_date: dict[date, set[WorkdayExceptionTime]],
        target_balance: int,
        entries_by_transaction_id: dict[str, PtoTransactionEntryView] | None = None,
    ) -> PtoSavingsForecast:
        projection = self.__calculate_projection_service.handle(
            bank,
            transactions,
            today,
            window_start,
            scheduled_shifts_by_date,
            entries_by_transaction_id,
        )
        available = max(projection.remaining_balance - target_balance, 0)
        recommended_per_workday = (
            available / projection.projectable_workdays
            if projection.projectable_workdays
            else 0.0
        )

        return PtoSavingsForecast(
            year=projection.year,
            as_of=projection.as_of,
            window_start=projection.window_start,
            elapsed_workdays=projection.elapsed_workdays,
            remaining_workdays=projection.remaining_workdays,
            total_budget=projection.total_budget,
            used=projection.used,
            remaining_balance=projection.remaining_balance,
            average_usage=self.__build_average_rate(
                projection.average_per_workday, projection.monthly_workdays
            ),
            projected_year_end_balance=projection.projected_year_end_balance,
            target_balance=target_balance,
            on_track=projection.projected_year_end_balance >= target_balance,
            target_reachable=projection.remaining_balance >= target_balance,
            budget_exhausted=projection.remaining_balance < 0,
            recommended_usage=self.__build_recommended_rate(
                recommended_per_workday, projection.monthly_workdays
            ),
        )

    @staticmethod
    def __build_average_rate(
        per_workday: float, monthly_workdays: float
    ) -> PtoForecastRate:
        return PtoForecastRate(
            per_workday=round(per_workday, 2),
            per_week=round(per_workday * 5, 2),
            per_month=round(per_workday * monthly_workdays, 2),
        )

    @classmethod
    def __build_recommended_rate(
        cls, per_workday: float, monthly_workdays: float
    ) -> PtoForecastRate:
        return PtoForecastRate(
            per_workday=cls.__round_down(per_workday),
            per_week=cls.__round_down(per_workday * 5),
            per_month=cls.__round_down(per_workday * monthly_workdays),
        )

    @staticmethod
    def __round_down(value: float) -> float:
        return float(Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_DOWN))


CalculatePtoSavingsForecastServiceDep = Annotated[
    CalculatePtoSavingsForecastService, Depends()
]
