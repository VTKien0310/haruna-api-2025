from datetime import date, datetime, timezone
from typing import TypeAlias
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlmodel import SQLModel, select

from app.database import DbSessionManager, PtoBankRecord, PtoTransactionRecord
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
TOKEN = "savings-forecast-token"
DatabaseSnapshot: TypeAlias = tuple[
    dict[str, tuple[int, int, int]], list[tuple[str, str, int, int]]
]


class _FixedTodayService:
    def __init__(self, today: date) -> None:
        self.__today = today

    def handle(self) -> date:
        return self.__today


def _set_today(client: TestClient) -> None:
    client.app.dependency_overrides[GetWorkdayExceptionTodayService] = lambda: (
        _FixedTodayService(AS_OF)
    )


def _authenticated_headers(supabase: SqliteSupabasePort) -> dict[str, str]:
    supabase.auth().register(TOKEN, user_id=TEST_USER_ID)
    return {"Authorization": f"Bearer {TOKEN}"}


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
    bank_id: UUID, value: int, *, transaction_type: int = 0
) -> PtoTransactionRecord:
    return PtoTransactionRecord(
        pto_bank_id=bank_id,
        entry_id=uuid4(),
        cause="time_off_entries_create",
        type=transaction_type,
        value=value,
        exceed_bank_value=0,
        created_at=datetime(2026, 6, 1, tzinfo=timezone.utc),
    )


async def _add_records(
    db_session_manager: DbSessionManager, *records: SQLModel
) -> None:
    async with db_session_manager.transaction() as db_session:
        db_session.add_all(records)


async def _snapshot(db_session_manager: DbSessionManager) -> DatabaseSnapshot:
    async with db_session_manager.session() as db_session:
        banks = (await db_session.exec(select(PtoBankRecord))).all()
        transactions = (await db_session.exec(select(PtoTransactionRecord))).all()

    return (
        {
            str(bank.id): (
                bank.annual_balance,
                bank.seniority_balance,
                bank.extended_balance,
            )
            for bank in banks
        },
        sorted(
            (
                str(transaction.id),
                str(transaction.pto_bank_id),
                transaction.type,
                transaction.value,
            )
            for transaction in transactions
        ),
    )


async def test_create_pto_savings_forecast_returns_full_zero_target_forecast(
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

    savings_response = db_client.post(
        "/api/pto/banks/current/savings-forecast",
        headers=headers,
        json={"target_balance": 0},
    )
    usage_response = db_client.get("/api/pto/banks/current/forecast", headers=headers)

    assert savings_response.status_code == 200
    assert usage_response.status_code == 200
    content = savings_response.json()["content"]
    usage_content = usage_response.json()["content"]
    assert savings_response.json()["ok"] == 1
    assert set(content) == set(usage_content) | {"target_balance", "target_reachable"}
    for field in (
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
    ):
        assert content[field] == usage_content[field]
    assert content["target_balance"] == 0
    assert content["target_reachable"] == 1
    assert content["recommended_usage"] is not None
    for flag in ("on_track", "target_reachable", "budget_exhausted"):
        assert content[flag] in (0, 1)
        assert type(content[flag]) is int


@pytest.mark.parametrize(
    "body",
    [
        pytest.param({}, id="missing"),
        pytest.param({"target_balance": -1}, id="negative"),
        pytest.param({"target_balance": 1.5}, id="non-integer"),
    ],
)
async def test_create_pto_savings_forecast_rejects_invalid_target(
    db_client: TestClient,
    supabase: SqliteSupabasePort,
    body: dict[str, object],
) -> None:
    headers = _authenticated_headers(supabase)

    response = db_client.post(
        "/api/pto/banks/current/savings-forecast", headers=headers, json=body
    )

    assert response.status_code == 422
    assert response.json()["ok"] == 0
    assert response.json()["content"]["error"]["code"] == "validation_error"


async def test_create_pto_savings_forecast_requires_authentication(
    db_client: TestClient,
) -> None:
    response = db_client.post(
        "/api/pto/banks/current/savings-forecast",
        json={"target_balance": 960},
    )

    assert response.status_code == 401
    assert response.json()["content"]["error"]["code"] == "unauthorized"


async def test_create_pto_savings_forecast_returns_404_for_missing_profile(
    db_client: TestClient,
    supabase: SqliteSupabasePort,
) -> None:
    _set_today(db_client)
    headers = _authenticated_headers(supabase)

    response = db_client.post(
        "/api/pto/banks/current/savings-forecast",
        headers=headers,
        json={"target_balance": 960},
    )

    assert response.status_code == 404
    assert response.json()["content"]["error"]["code"] == "profile_not_found"


async def test_create_pto_savings_forecast_returns_404_for_missing_bank(
    db_client: TestClient,
    db_session_manager: DbSessionManager,
    supabase: SqliteSupabasePort,
) -> None:
    _set_today(db_client)
    headers = _authenticated_headers(supabase)
    await _add_records(db_session_manager, make_profile_record())

    response = db_client.post(
        "/api/pto/banks/current/savings-forecast",
        headers=headers,
        json={"target_balance": 960},
    )

    assert response.status_code == 404
    assert response.json()["content"]["error"]["code"] == "pto_bank_not_found"


async def test_create_pto_savings_forecast_only_reads_callers_bank_and_transactions(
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
        _transaction_record(TEST_PTO_BANK_ID, 1000),
        _transaction_record(other_bank_id, 10_000),
    )
    before = await _snapshot(db_session_manager)

    response = db_client.post(
        "/api/pto/banks/current/savings-forecast",
        headers=headers,
        json={"target_balance": 1000},
    )

    after = await _snapshot(db_session_manager)
    assert response.status_code == 200
    content = response.json()["content"]
    assert content["total_budget"] == 5000
    assert content["used"] == 1000
    assert content["remaining_balance"] == 4000
    assert content["target_reachable"] == 1
    assert before == after
