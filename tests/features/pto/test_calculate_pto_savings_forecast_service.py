from dataclasses import replace
from datetime import date, datetime

from app.features.attendance.entities import WorkdayExceptionTime
from app.features.pto.data import PtoTransactionEntryView
from app.features.pto.entities import PtoBank, PtoTransaction
from app.features.pto.services import (
    CalculatePtoSavingsForecastService,
    PtoSavingsForecast,
    PtoUsageProjection,
)


def _projection(**overrides: int | float) -> PtoUsageProjection:
    projection = PtoUsageProjection(
        year=2026,
        as_of=date(2026, 6, 15),
        window_start=date(2026, 1, 1),
        elapsed_workdays=50.0,
        remaining_workdays=100.0,
        projectable_workdays=100.0,
        monthly_workdays=20.0,
        total_budget=5000,
        used=2000,
        remaining_balance=3000,
        average_per_workday=40.0,
        projected_year_end_balance=1000,
    )
    return replace(projection, **overrides)


class _FixedProjectionService:
    def __init__(self, projection: PtoUsageProjection) -> None:
        self.__projection = projection

    def handle(
        self,
        bank: PtoBank,
        transactions: list[PtoTransaction],
        today: date,
        window_start: date,
        scheduled_shifts_by_date: dict[date, set[WorkdayExceptionTime]],
        entries_by_transaction_id: dict[str, PtoTransactionEntryView] | None = None,
    ) -> PtoUsageProjection:
        return self.__projection


def _forecast(
    projection: PtoUsageProjection, target_balance: int
) -> PtoSavingsForecast:
    service = CalculatePtoSavingsForecastService(_FixedProjectionService(projection))
    return service.handle(
        bank=PtoBank(
            id="bank-id",
            owner_id="owner-id",
            annual_balance=projection.total_budget,
            extended_balance=0,
            seniority_balance=0,
            original_annual_balance=projection.total_budget,
            original_extended_balance=0,
            original_seniority_balance=0,
            year=projection.year,
            created_at=datetime(projection.year, 1, 1),
            updated_at=datetime(projection.year, 1, 1),
        ),
        transactions=[],
        today=projection.as_of,
        window_start=projection.window_start,
        scheduled_shifts_by_date={},
        target_balance=target_balance,
    )


def test_on_track_response_still_includes_recommended_usage() -> None:
    result = _forecast(_projection(), target_balance=1000)

    assert result.on_track == 1
    assert result.target_reachable == 1
    assert result.recommended_usage.per_workday == 20


def test_off_track_but_reachable_uses_balance_above_target() -> None:
    result = _forecast(_projection(projected_year_end_balance=900), target_balance=1000)

    assert result.on_track == 0
    assert result.target_reachable == 1
    assert result.recommended_usage.per_workday == 20


def test_unreachable_target_returns_zero_recommended_usage() -> None:
    result = _forecast(_projection(), target_balance=4000)

    assert result.on_track == 0
    assert result.target_reachable == 0
    assert result.recommended_usage.per_workday == 0
    assert result.recommended_usage.per_week == 0
    assert result.recommended_usage.per_month == 0


def test_target_equal_to_remaining_balance_is_reachable_with_zero_rate() -> None:
    result = _forecast(_projection(), target_balance=3000)

    assert result.target_reachable == 1
    assert result.recommended_usage.per_workday == 0


def test_booked_future_leave_is_excluded_from_recommended_rate() -> None:
    result = _forecast(
        _projection(
            remaining_workdays=100, projectable_workdays=50, remaining_balance=2200
        ),
        target_balance=1000,
    )

    assert result.remaining_balance == 2200
    assert result.remaining_workdays == 100
    assert result.recommended_usage.per_workday == 24


def test_recommended_rates_round_down_to_preserve_target() -> None:
    result = _forecast(
        _projection(
            projectable_workdays=3,
            monthly_workdays=4,
            remaining_balance=1000,
            average_per_workday=1.236,
        ),
        target_balance=0,
    )

    assert result.recommended_usage.per_workday == 333.33
    assert result.recommended_usage.per_week == 1666.66
    assert result.recommended_usage.per_month == 1333.33
    assert result.recommended_usage.per_workday * 3 <= 1000
    assert result.average_usage.per_workday == 1.24


def test_no_projectable_workdays_returns_zero_recommended_rate() -> None:
    result = _forecast(_projection(projectable_workdays=0), target_balance=1000)

    assert result.target_reachable == 1
    assert result.recommended_usage.per_workday == 0


def test_negative_remaining_balance_is_exhausted_and_unreachable() -> None:
    result = _forecast(
        _projection(remaining_balance=-100, projected_year_end_balance=-100),
        target_balance=0,
    )

    assert result.budget_exhausted == 1
    assert result.target_reachable == 0
    assert result.recommended_usage.per_workday == 0
