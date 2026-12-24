from datetime import date, datetime, time, timezone
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlmodel import SQLModel

from app.database import (
    CheckInEntryRecord,
    DbSessionManager,
    LeaveWorkEntryRecord,
    MissCheckInEntryRecord,
    PtoAffectEntryRecord,
    PtoBankRecord,
    PtoTransactionRecord,
    RemoteWorkEntryRecord,
    TimeOffEntryRecord,
    WorkTimeEntryRecord,
)
from app.features.attendance.entities import TimeOffType
from app.features.pto.entities import PtoAffectEntryType
from app.features.attendance.services import GetWorkdayExceptionTodayService
from tests.factories.database_records import (
    TEST_PTO_BANK_ID,
    TEST_USER_ID,
    TEST_USER_UUID,
    make_profile_record,
    make_pto_bank_record,
)
from tests.fakes.sqlite_supabase import SqliteSupabasePort

AS_OF = date(2026, 6, 15)
TOKEN = "forecast-token"


class _FixedTodayService:
    def __init__(self, today: date) -> None:
        self.__today = today

    def handle(self) -> date:
        return self.__today


def _set_today(client: TestClient, today: date = AS_OF) -> None:
    client.app.dependency_overrides[GetWorkdayExceptionTodayService] = lambda: (
        _FixedTodayService(today)
    )


def _bank_record(
    *,
    bank_id: UUID = TEST_PTO_BANK_ID,
    owner_id: UUID = TEST_USER_UUID,
    budget: int,
) -> PtoBankRecord:
    return make_pto_bank_record(
        id=bank_id,
        owner_id=owner_id,
        year=AS_OF.year,
        annual_balance=budget,
        seniority_balance=0,
        extended_balance=0,
        original_annual_balance=budget,
        original_seniority_balance=0,
        original_extended_balance=0,
    )


def _transaction_record(
    bank_id: UUID,
    value: int,
    *,
    transaction_type: int = 0,
    time_off_type: TimeOffType = TimeOffType.FULL_DAY,
    exceed_bank_value: int = 0,
) -> PtoTransactionRecord:
    return PtoTransactionRecord(
        pto_bank_id=bank_id,
        entry_id=uuid4(),
        cause="time_off_entries_create",
        type=transaction_type,
        value=value,
        exceed_bank_value=exceed_bank_value,
        created_at=datetime(2026, 6, 1, tzinfo=timezone.utc),
    )


async def _add_records(
    db_session_manager: DbSessionManager, *records: SQLModel
) -> None:
    async with db_session_manager.transaction() as session:
        session.add_all(records)


def _authenticated_headers(supabase: SqliteSupabasePort) -> dict[str, str]:
    supabase.auth().register(TOKEN, user_id=TEST_USER_ID)
    return {"Authorization": f"Bearer {TOKEN}"}


async def test_get_pto_usage_forecast_returns_current_year_shape(
    db_client: TestClient,
    db_session_manager: DbSessionManager,
    supabase: SqliteSupabasePort,
) -> None:
    _set_today(db_client)
    headers = _authenticated_headers(supabase)
    await _add_records(
        db_session_manager,
        make_profile_record(),
        _bank_record(budget=10_000),
        _transaction_record(TEST_PTO_BANK_ID, 1200),
        _transaction_record(TEST_PTO_BANK_ID, 200, transaction_type=1),
    )

    response = db_client.get("/api/pto/banks/current/forecast", headers=headers)

    assert response.status_code == 200
    body = response.json()
    assert body["ok"] == 1
    content = body["content"]
    assert set(content) == {
        "year",
        "as_of",
        "window_start",
        "elapsed_workdays",
        "remaining_workdays",
        "total_budget",
        "used",
        "remaining_balance",
        "average_usage",
        "projected_year_end_balance",
        "on_track",
        "budget_exhausted",
        "recommended_usage",
    }
    assert content["year"] == AS_OF.year
    assert content["as_of"] == AS_OF.isoformat()
    assert content["total_budget"] == 10_000
    assert content["used"] == 1000
    assert content["remaining_balance"] == 9000
    assert content["elapsed_workdays"] > 0
    assert content["average_usage"]["per_workday"] == round(
        1000 / content["elapsed_workdays"], 2
    )
    assert content["on_track"] == 1
    assert type(content["on_track"]) is int
    assert content["budget_exhausted"] == 0
    assert type(content["budget_exhausted"]) is int
    assert content["recommended_usage"] is None


async def test_get_pto_usage_forecast_returns_404_for_missing_bank(
    db_client: TestClient,
    db_session_manager: DbSessionManager,
    supabase: SqliteSupabasePort,
) -> None:
    _set_today(db_client)
    headers = _authenticated_headers(supabase)
    await _add_records(db_session_manager, make_profile_record())

    response = db_client.get("/api/pto/banks/current/forecast", headers=headers)

    assert response.status_code == 404
    assert response.json()["content"]["error"]["code"] == "pto_bank_not_found"


async def test_get_pto_usage_forecast_returns_404_for_missing_profile(
    db_client: TestClient, supabase: SqliteSupabasePort
) -> None:
    _set_today(db_client)
    headers = _authenticated_headers(supabase)

    response = db_client.get("/api/pto/banks/current/forecast", headers=headers)

    assert response.status_code == 404
    assert response.json()["content"]["error"]["code"] == "profile_not_found"


async def test_get_pto_usage_forecast_requires_authentication(
    db_client: TestClient,
) -> None:
    response = db_client.get("/api/pto/banks/current/forecast")

    assert response.status_code == 401
    assert response.json()["content"]["error"]["code"] == "unauthorized"


async def test_get_pto_usage_forecast_ignores_other_users_bank_and_transactions(
    db_client: TestClient,
    db_session_manager: DbSessionManager,
    supabase: SqliteSupabasePort,
) -> None:
    _set_today(db_client)
    headers = _authenticated_headers(supabase)
    other_owner_id = uuid4()
    other_bank_id = uuid4()
    await _add_records(
        db_session_manager,
        make_profile_record(),
        _bank_record(budget=5000),
        _bank_record(bank_id=other_bank_id, owner_id=other_owner_id, budget=20_000),
        _transaction_record(other_bank_id, 10_000),
    )

    response = db_client.get("/api/pto/banks/current/forecast", headers=headers)

    assert response.status_code == 200
    content = response.json()["content"]
    assert content["total_budget"] == 5000
    assert content["used"] == 0
    assert content["remaining_balance"] == 5000


async def test_get_pto_usage_forecast_reports_overdraft_and_zero_recommendation(
    db_client: TestClient,
    db_session_manager: DbSessionManager,
    supabase: SqliteSupabasePort,
) -> None:
    _set_today(db_client)
    headers = _authenticated_headers(supabase)
    await _add_records(
        db_session_manager,
        make_profile_record(),
        _bank_record(budget=1000),
        _transaction_record(TEST_PTO_BANK_ID, 1200, exceed_bank_value=200),
    )

    response = db_client.get("/api/pto/banks/current/forecast", headers=headers)

    assert response.status_code == 200
    content = response.json()["content"]
    assert content["used"] == 1200
    assert content["remaining_balance"] == -200
    assert content["budget_exhausted"] == 1
    assert content["recommended_usage"]["per_workday"] == 0


async def test_get_pto_usage_forecast_recommends_rate_when_projection_is_negative(
    db_client: TestClient,
    db_session_manager: DbSessionManager,
    supabase: SqliteSupabasePort,
) -> None:
    _set_today(db_client)
    headers = _authenticated_headers(supabase)
    await _add_records(
        db_session_manager,
        make_profile_record(),
        _bank_record(budget=10_000),
        _transaction_record(TEST_PTO_BANK_ID, 9999),
    )

    response = db_client.get("/api/pto/banks/current/forecast", headers=headers)

    assert response.status_code == 200
    content = response.json()["content"]
    assert content["remaining_balance"] == 1
    assert content["projected_year_end_balance"] < 0
    assert content["on_track"] == 0
    assert content["budget_exhausted"] == 0
    assert content["recommended_usage"]["per_workday"] == round(
        1 / content["remaining_workdays"], 2
    )


def _linked_time_off(
    day: date,
    value: int,
    *,
    transaction_type: int = 0,
    time_off_type: TimeOffType = TimeOffType.FULL_DAY,
    bank_id: UUID = TEST_PTO_BANK_ID,
    owner_id: UUID = TEST_USER_UUID,
) -> tuple[list[SQLModel], PtoTransactionRecord]:
    entry = TimeOffEntryRecord(date=day, type=time_off_type)
    affect = PtoAffectEntryRecord(
        owner_id=owner_id,
        entry_id=entry.id,
        entry_type=PtoAffectEntryType.TIME_OFF.value,
        no_deduction=0,
        title="Time off",
        note="",
    )
    transaction = PtoTransactionRecord(
        pto_bank_id=bank_id,
        entry_id=affect.id,
        cause="time_off_entries_create",
        type=transaction_type,
        value=value,
        exceed_bank_value=0,
        created_at=datetime(2026, 6, 1, tzinfo=timezone.utc),
    )
    return [entry, affect, transaction], transaction


async def test_get_pto_usage_forecast_excludes_future_booked_leave_from_used(
    db_client: TestClient,
    db_session_manager: DbSessionManager,
    supabase: SqliteSupabasePort,
) -> None:
    _set_today(db_client)
    headers = _authenticated_headers(supabase)
    past_records, _ = _linked_time_off(date(2026, 6, 10), 300)
    future_records, _ = _linked_time_off(date(2026, 6, 20), 500)
    await _add_records(
        db_session_manager,
        make_profile_record(),
        _bank_record(budget=10_000),
        *past_records,
        *future_records,
    )

    response = db_client.get("/api/pto/banks/current/forecast", headers=headers)

    assert response.status_code == 200
    content = response.json()["content"]
    assert content["used"] == 300
    assert content["average_usage"]["per_workday"] == round(
        300 / content["elapsed_workdays"], 2
    )
    assert content["remaining_balance"] == 9200
    assert content["projected_year_end_balance"] == round(
        9200 - 300 / content["elapsed_workdays"] * content["remaining_workdays"]
    )


@pytest.mark.parametrize(
    "leave_day",
    [
        pytest.param(AS_OF, id="today"),
        pytest.param(date(2026, 6, 10), id="past"),
    ],
)
async def test_get_pto_usage_forecast_counts_leave_dated_today_or_earlier(
    db_client: TestClient,
    db_session_manager: DbSessionManager,
    supabase: SqliteSupabasePort,
    leave_day: date,
) -> None:
    _set_today(db_client)
    headers = _authenticated_headers(supabase)
    records, _ = _linked_time_off(leave_day, 240)
    await _add_records(
        db_session_manager,
        make_profile_record(),
        _bank_record(budget=10_000),
        *records,
    )

    response = db_client.get("/api/pto/banks/current/forecast", headers=headers)

    assert response.status_code == 200
    content = response.json()["content"]
    assert content["used"] == 240
    assert content["remaining_balance"] == 9760


async def test_get_pto_usage_forecast_resolves_dates_for_every_entry_type(
    db_client: TestClient,
    db_session_manager: DbSessionManager,
    supabase: SqliteSupabasePort,
) -> None:
    _set_today(db_client)
    headers = _authenticated_headers(supabase)
    future_day = date(2026, 6, 20)
    entries = [
        (
            PtoAffectEntryType.CHECK_IN,
            CheckInEntryRecord(date=future_day, time=time(9)),
        ),
        (
            PtoAffectEntryType.REMOTE_WORK,
            RemoteWorkEntryRecord(date=future_day, type=0),
        ),
        (
            PtoAffectEntryType.WORK_TIME,
            WorkTimeEntryRecord(date=future_day, type=0, duration=60, time=0),
        ),
        (
            PtoAffectEntryType.LEAVE_WORK,
            LeaveWorkEntryRecord(date=future_day, start=time(9), end=time(10)),
        ),
        (
            PtoAffectEntryType.MISS_CHECK_IN,
            MissCheckInEntryRecord(date=future_day, penalty=50),
        ),
    ]
    records: list[SQLModel] = [make_profile_record(), _bank_record(budget=10_000)]
    for entry_type, entry in entries:
        affect = PtoAffectEntryRecord(
            owner_id=TEST_USER_UUID,
            entry_id=entry.id,
            entry_type=entry_type.value,
            no_deduction=0,
            title="Future entry",
            note="",
        )
        records.extend(
            [
                entry,
                affect,
                PtoTransactionRecord(
                    pto_bank_id=TEST_PTO_BANK_ID,
                    entry_id=affect.id,
                    cause=f"{entry_type.value}_create",
                    type=0,
                    value=50,
                    exceed_bank_value=0,
                    created_at=datetime(2026, 6, 1, tzinfo=timezone.utc),
                ),
            ]
        )
    await _add_records(db_session_manager, *records)

    response = db_client.get("/api/pto/banks/current/forecast", headers=headers)

    assert response.status_code == 200
    content = response.json()["content"]
    assert content["used"] == 0
    assert content["remaining_balance"] == 9750


async def _forecast_content(
    db_client: TestClient, headers: dict[str, str]
) -> dict[str, object]:
    response = db_client.get("/api/pto/banks/current/forecast", headers=headers)
    assert response.status_code == 200
    return response.json()["content"]


async def test_get_pto_usage_forecast_skips_fully_booked_future_day_in_projection(
    db_client: TestClient,
    db_session_manager: DbSessionManager,
    supabase: SqliteSupabasePort,
) -> None:
    _set_today(db_client)
    headers = _authenticated_headers(supabase)
    past_records, _ = _linked_time_off(date(2026, 6, 10), 300)
    await _add_records(
        db_session_manager,
        make_profile_record(),
        _bank_record(budget=10_000),
        *past_records,
    )
    baseline = await _forecast_content(db_client, headers)

    future_records, _ = _linked_time_off(date(2026, 6, 22), 480)
    await _add_records(db_session_manager, *future_records)
    content = await _forecast_content(db_client, headers)

    assert content["used"] == 300
    assert content["remaining_balance"] == 9220
    assert content["remaining_workdays"] == baseline["remaining_workdays"]
    rate = 300 / content["elapsed_workdays"]
    assert content["projected_year_end_balance"] == round(
        9220 - rate * (content["remaining_workdays"] - 1)
    )


async def test_get_pto_usage_forecast_counts_half_booked_future_day_as_half(
    db_client: TestClient,
    db_session_manager: DbSessionManager,
    supabase: SqliteSupabasePort,
) -> None:
    _set_today(db_client)
    headers = _authenticated_headers(supabase)
    past_records, _ = _linked_time_off(date(2026, 6, 10), 300)
    future_records, _ = _linked_time_off(
        date(2026, 6, 22), 240, time_off_type=TimeOffType.MORNING
    )
    await _add_records(
        db_session_manager,
        make_profile_record(),
        _bank_record(budget=10_000),
        *past_records,
        *future_records,
    )

    content = await _forecast_content(db_client, headers)

    assert content["used"] == 300
    assert content["remaining_balance"] == 9460
    rate = 300 / content["elapsed_workdays"]
    assert content["projected_year_end_balance"] == round(
        9460 - rate * (content["remaining_workdays"] - 0.5)
    )


async def test_get_pto_usage_forecast_counts_refunded_future_day_normally(
    db_client: TestClient,
    db_session_manager: DbSessionManager,
    supabase: SqliteSupabasePort,
) -> None:
    _set_today(db_client)
    headers = _authenticated_headers(supabase)
    past_records, _ = _linked_time_off(date(2026, 6, 10), 300)
    future_records, future_transaction = _linked_time_off(date(2026, 6, 22), 480)
    refund = PtoTransactionRecord(
        pto_bank_id=TEST_PTO_BANK_ID,
        entry_id=future_transaction.entry_id,
        cause="time_off_entries_update",
        type=1,
        value=480,
        exceed_bank_value=0,
        created_at=datetime(2026, 6, 2, tzinfo=timezone.utc),
    )
    await _add_records(
        db_session_manager,
        make_profile_record(),
        _bank_record(budget=10_000),
        *past_records,
        *future_records,
        refund,
    )

    content = await _forecast_content(db_client, headers)

    assert content["used"] == 300
    assert content["remaining_balance"] == 9700
    rate = 300 / content["elapsed_workdays"]
    assert content["projected_year_end_balance"] == round(
        9700 - rate * content["remaining_workdays"]
    )
