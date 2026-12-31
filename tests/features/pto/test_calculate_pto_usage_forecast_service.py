from datetime import date, datetime, time
from uuid import uuid4

import pytest

from app.features.attendance.entities import TimeOffType, WorkdayExceptionTime
from app.features.pto.data import PtoTransactionEntryView
from app.features.pto.entities import (
    PtoAffectEntryType,
    PtoBank,
    PtoTransaction,
    PtoTransactionCause,
    PtoTransactionType,
)
from app.features.pto.services import (
    CalculatePtoUsageForecastService,
    CalculatePtoUsageProjectionService,
)

MORNING = WorkdayExceptionTime.MORNING
AFTERNOON = WorkdayExceptionTime.AFTERNOON
FULL_DAY = {MORNING, AFTERNOON}
TODAY = date(2026, 1, 5)


def _bank(total_budget: int = 10_000) -> PtoBank:
    return PtoBank(
        id="bank-id",
        owner_id="owner-id",
        annual_balance=total_budget,
        extended_balance=0,
        seniority_balance=0,
        original_annual_balance=total_budget,
        original_extended_balance=0,
        original_seniority_balance=0,
        year=2026,
        created_at=datetime(2026, 1, 1),
        updated_at=datetime(2026, 1, 1),
    )


def _transaction(value: int, transaction_type: PtoTransactionType) -> PtoTransaction:
    return PtoTransaction(
        id=str(uuid4()),
        pto_bank_id="bank-id",
        entry_id=str(uuid4()),
        cause=PtoTransactionCause.TIME_OFF_CREATE,
        type=transaction_type,
        value=value,
        exceed_bank_value=0,
        created_at=datetime(2026, 1, 2),
    )


def _forecast(
    *,
    bank: PtoBank | None = None,
    transactions: list[PtoTransaction] | None = None,
    today: date = TODAY,
    window_start: date = date(2026, 1, 1),
    scheduled_shifts_by_date: dict[date, set[WorkdayExceptionTime]] | None = None,
):
    return CalculatePtoUsageForecastService(
        CalculatePtoUsageProjectionService()
    ).handle(
        bank or _bank(),
        transactions or [],
        today,
        window_start,
        scheduled_shifts_by_date or {},
    )


def test_on_track_forecast_uses_net_usage_and_returns_no_recommendation() -> None:
    shifts = {
        date(2026, 1, 2): FULL_DAY,
        date(2026, 1, 3): set(),
        date(2026, 1, 4): set(),
        date(2026, 1, 5): {MORNING},
    }

    result = _forecast(
        bank=_bank(1000),
        transactions=[_transaction(100, PtoTransactionType.DECREASE)],
        scheduled_shifts_by_date=shifts,
    )

    assert result.elapsed_workdays == 1
    assert result.remaining_workdays == 0.5
    assert result.used == 100
    assert result.remaining_balance == 900
    assert result.average_usage.per_workday == 100
    assert result.average_usage.per_week == 500
    assert result.on_track is True
    assert result.budget_exhausted is False
    assert result.recommended_usage is None


def test_negative_projection_returns_maximum_sustainable_rate() -> None:
    shifts = {
        date(2026, 1, 2): FULL_DAY,
        date(2026, 1, 5): FULL_DAY,
        date(2026, 1, 6): FULL_DAY,
    }

    result = _forecast(
        bank=_bank(2400),
        transactions=[_transaction(1000, PtoTransactionType.DECREASE)],
        scheduled_shifts_by_date=shifts,
    )

    assert result.elapsed_workdays == 1
    assert result.remaining_workdays == 2
    assert result.projected_year_end_balance == -600
    assert result.on_track is False
    assert result.recommended_usage is not None
    assert result.recommended_usage.per_workday == 700
    assert result.recommended_usage.per_week == 3500
    assert result.recommended_usage.per_month == 175


def test_overdraft_is_included_and_recommended_rate_is_zero() -> None:
    result = _forecast(
        bank=_bank(1000),
        transactions=[_transaction(1200, PtoTransactionType.DECREASE)],
        scheduled_shifts_by_date={
            date(2026, 1, 2): FULL_DAY,
            date(2026, 1, 5): FULL_DAY,
        },
    )

    assert result.used == 1200
    assert result.remaining_balance == -200
    assert result.budget_exhausted is True
    assert result.recommended_usage is not None
    assert result.recommended_usage.per_workday == 0


def test_restoration_reduces_net_usage() -> None:
    result = _forecast(
        bank=_bank(1000),
        transactions=[
            _transaction(300, PtoTransactionType.DECREASE),
            _transaction(100, PtoTransactionType.INCREASE),
        ],
    )

    assert result.used == 200
    assert result.remaining_balance == 800


def test_half_shifts_count_as_half_workdays_and_weekends_without_shifts_count_zero() -> (
    None
):
    result = _forecast(
        bank=_bank(1000),
        transactions=[_transaction(100, PtoTransactionType.DECREASE)],
        scheduled_shifts_by_date={
            date(2026, 1, 2): {MORNING},
            date(2026, 1, 3): set(),
            date(2026, 1, 5): {AFTERNOON},
        },
    )

    assert result.elapsed_workdays == 0.5
    assert result.remaining_workdays == 0.5
    assert result.average_usage.per_workday == 200


def test_no_elapsed_workdays_returns_zero_average_and_remaining_balance_projection() -> (
    None
):
    result = _forecast(
        bank=_bank(2000),
        transactions=[_transaction(200, PtoTransactionType.DECREASE)],
        today=date(2026, 1, 1),
        scheduled_shifts_by_date={date(2026, 1, 1): FULL_DAY},
    )

    assert result.elapsed_workdays == 0
    assert result.average_usage.per_workday == 0
    assert result.projected_year_end_balance == result.remaining_balance == 1800


def test_midyear_window_start_excludes_earlier_scheduled_workdays() -> None:
    result = _forecast(
        bank=_bank(10_000),
        transactions=[_transaction(200, PtoTransactionType.DECREASE)],
        today=date(2026, 6, 4),
        window_start=date(2026, 6, 1),
        scheduled_shifts_by_date={
            date(2026, 5, 29): FULL_DAY,
            date(2026, 6, 1): FULL_DAY,
            date(2026, 6, 2): {MORNING},
            date(2026, 6, 4): FULL_DAY,
        },
    )

    assert result.window_start == date(2026, 6, 1)
    assert result.elapsed_workdays == 1.5
    assert result.remaining_workdays == 1
    assert result.average_usage.per_workday == 133.33


@pytest.mark.parametrize(
    ("transaction_values", "expected_used"),
    [
        pytest.param([(10, PtoTransactionType.DECREASE)], 10, id="decrease"),
        pytest.param([(10, PtoTransactionType.INCREASE)], -10, id="increase"),
    ],
)
def test_transaction_values_are_netted(
    transaction_values: list[tuple[int, PtoTransactionType]], expected_used: int
) -> None:
    result = _forecast(
        transactions=[
            _transaction(value, transaction_type)
            for value, transaction_type in transaction_values
        ]
    )

    assert result.used == expected_used


SHIFTS_AROUND_TODAY = {
    date(2026, 1, 2): FULL_DAY,
    date(2026, 1, 5): FULL_DAY,
    date(2026, 1, 6): FULL_DAY,
}


def _time_off(
    day: date, period: TimeOffType = TimeOffType.FULL_DAY
) -> PtoTransactionEntryView:
    return PtoTransactionEntryView(
        affect_entry_id=str(uuid4()),
        entry_type=PtoAffectEntryType.TIME_OFF,
        date=day,
        period=period,
    )


def _dated_forecast(
    dated_transactions: list[
        tuple[PtoTransaction, date] | tuple[PtoTransaction, PtoTransactionEntryView]
    ],
    bank: PtoBank | None = None,
    extra_transactions: list[tuple[PtoTransaction, PtoTransactionEntryView]]
    | None = None,
):
    """Each item is a transaction with its entry date (full-day time off) or entry."""
    entries: dict[str, PtoTransactionEntryView] = {}
    transactions: list[PtoTransaction] = []
    for transaction, entry_or_day in [*dated_transactions, *(extra_transactions or [])]:
        entries[transaction.id] = (
            entry_or_day
            if isinstance(entry_or_day, PtoTransactionEntryView)
            else _time_off(entry_or_day)
        )
        if transaction not in transactions:
            transactions.append(transaction)
    return CalculatePtoUsageForecastService(
        CalculatePtoUsageProjectionService()
    ).handle(
        bank or _bank(2400),
        transactions,
        TODAY,
        date(2026, 1, 1),
        SHIFTS_AROUND_TODAY,
        entries,
    )


def test_future_booked_leave_is_excluded_from_used_to_date_and_rate() -> None:
    past = _transaction(100, PtoTransactionType.DECREASE)
    future = _transaction(400, PtoTransactionType.DECREASE)

    result = _dated_forecast([(past, date(2026, 1, 2)), (future, date(2026, 1, 6))])

    assert result.elapsed_workdays == 1
    assert result.used == 100
    assert result.average_usage.per_workday == 100
    # Future booked leave is already deducted, so it still reduces the balance.
    assert result.remaining_balance == 1900
    # Jan 6 is fully booked, so only Jan 5 is projected at the average rate.
    assert result.remaining_workdays == 2
    assert result.projected_year_end_balance == 1800


def test_leave_dated_today_counts_as_used_to_date() -> None:
    today_leave = _transaction(150, PtoTransactionType.DECREASE)

    result = _dated_forecast([(today_leave, TODAY)])

    assert result.used == 150
    assert result.average_usage.per_workday == 150
    assert result.remaining_balance == 2250


def test_past_leave_counts_as_used_to_date() -> None:
    past_leave = _transaction(250, PtoTransactionType.DECREASE)

    result = _dated_forecast([(past_leave, date(2026, 1, 2))])

    assert result.used == 250
    assert result.average_usage.per_workday == 250
    assert result.remaining_balance == 2150


def test_future_restoration_is_excluded_from_used_to_date() -> None:
    future_leave = _transaction(400, PtoTransactionType.DECREASE)
    future_restoration = _transaction(100, PtoTransactionType.INCREASE)
    future_day = date(2026, 1, 6)

    result = _dated_forecast(
        [(future_leave, future_day), (future_restoration, future_day)]
    )

    assert result.used == 0
    assert result.average_usage.per_workday == 0
    assert result.remaining_balance == 2100


def test_half_booked_future_day_counts_as_half_in_projection() -> None:
    past = _transaction(100, PtoTransactionType.DECREASE)
    future = _transaction(240, PtoTransactionType.DECREASE)

    result = _dated_forecast(
        [
            (past, date(2026, 1, 2)),
            (future, _time_off(date(2026, 1, 6), TimeOffType.MORNING)),
        ]
    )

    assert result.remaining_balance == 2060
    # Jan 5 (1) + unbooked afternoon of Jan 6 (0.5).
    assert result.projected_year_end_balance == 1910


def test_partial_future_leave_work_reduces_projection_by_its_minutes() -> None:
    past = _transaction(100, PtoTransactionType.DECREASE)
    future = _transaction(60, PtoTransactionType.DECREASE)
    leave_work = PtoTransactionEntryView(
        affect_entry_id=str(uuid4()),
        entry_type=PtoAffectEntryType.LEAVE_WORK,
        date=date(2026, 1, 6),
        start=time(9),
        end=time(10),
    )

    result = _dated_forecast([(past, date(2026, 1, 2)), (future, leave_work)])

    assert result.remaining_balance == 2240
    # Jan 5 (1) + Jan 6 minus one hour (0.875).
    assert result.projected_year_end_balance == round(2240 - 100 * 1.875)


def test_refunded_future_leave_counts_as_normal_remaining_workday() -> None:
    past = _transaction(100, PtoTransactionType.DECREASE)
    future = _transaction(480, PtoTransactionType.DECREASE)
    refund = _transaction(480, PtoTransactionType.INCREASE)
    entry = _time_off(date(2026, 1, 6))

    result = _dated_forecast(
        [(past, date(2026, 1, 2)), (future, entry)],
        extra_transactions=[(refund, entry)],
    )

    assert result.remaining_balance == 2300
    assert result.projected_year_end_balance == 2100


def test_future_day_without_booked_leave_counts_normally() -> None:
    past = _transaction(100, PtoTransactionType.DECREASE)

    result = _dated_forecast([(past, date(2026, 1, 2))])

    assert result.remaining_balance == 2300
    assert result.projected_year_end_balance == 2100


def test_recommended_rate_spreads_balance_over_unbooked_remaining_workdays() -> None:
    past = _transaction(1000, PtoTransactionType.DECREASE)
    future = _transaction(800, PtoTransactionType.DECREASE)

    result = _dated_forecast([(past, date(2026, 1, 2)), (future, date(2026, 1, 6))])

    # 600 - 1000 * 1 < 0, so a recommendation is returned for the one unbooked day.
    assert result.remaining_balance == 600
    assert result.projected_year_end_balance == -400
    assert result.recommended_usage is not None
    assert result.recommended_usage.per_workday == 600
