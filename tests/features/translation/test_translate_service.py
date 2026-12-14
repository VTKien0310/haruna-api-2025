import json
from datetime import datetime, timedelta, timezone
from uuid import UUID

import pytest
from sqlmodel import select

from app.database import DbSessionManager, TranslationHistoryRecord
from app.features.authentication.entities import User
from app.features.translation.data import (
    CreateTranslationHistoryWriter,
    DeleteOldestTranslationHistoriesWriter,
    LockTranslationHistoryOwnerWriter,
)
from app.features.translation.services import ListLanguagesService, TranslateService
from tests.factories.database_records import (
    TEST_USER_ID,
    TEST_USER_UUID,
    make_translation_history_record,
)
from tests.fakes.ai import AiApiFake

OTHER_USER_UUID = UUID("88888888-8888-4888-8888-888888888888")


def _service(
    db_session_manager: DbSessionManager,
    ai: AiApiFake,
    create_writer: CreateTranslationHistoryWriter | None = None,
) -> TranslateService:
    return TranslateService(
        ai,
        ListLanguagesService(),
        create_writer or CreateTranslationHistoryWriter(),
        DeleteOldestTranslationHistoriesWriter(),
        db_session_manager,
        LockTranslationHistoryOwnerWriter(),
    )


def _queue_translation(ai: AiApiFake, translated_text: str = "こんにちは") -> None:
    ai.queue_chat_completion(
        {
            "choices": [
                {
                    "message": {
                        "content": json.dumps({"translated_text": translated_text})
                    }
                }
            ]
        }
    )


def _user() -> User:
    return User(
        id=TEST_USER_ID,
        aud="authenticated",
        created_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
    )


def _history(
    index: int,
    owner_id: UUID = TEST_USER_UUID,
    source_text: str | None = None,
) -> TranslationHistoryRecord:
    return make_translation_history_record(
        id=UUID(int=index + 1),
        owner_id=owner_id,
        source_text=source_text or f"old-{index}",
        created_at=datetime(2026, 1, 1, tzinfo=timezone.utc) + timedelta(minutes=index),
    )


async def _histories(
    db_session_manager: DbSessionManager,
) -> list[TranslationHistoryRecord]:
    async with db_session_manager.session() as session:
        result = await session.exec(select(TranslationHistoryRecord))
        return list(result.all())


async def test_translate_service_stores_history(
    db_session_manager: DbSessionManager,
    ai: AiApiFake,
) -> None:
    _queue_translation(ai)

    translated = await _service(db_session_manager, ai).handle(
        _user(), "hello", "en", "ja"
    )

    assert translated == "こんにちは"
    rows = await _histories(db_session_manager)
    assert len(rows) == 1
    assert rows[0].owner_id == TEST_USER_UUID
    assert rows[0].source_text == "hello"
    assert rows[0].translation == "こんにちは"


async def test_translate_service_keeps_the_newest_sixty_histories_per_owner(
    db_session_manager: DbSessionManager,
    ai: AiApiFake,
) -> None:
    other_history = _history(100, OTHER_USER_UUID, "other")
    async with db_session_manager.transaction() as session:
        session.add_all([*(_history(index) for index in range(60)), other_history])
    _queue_translation(ai, "新しい訳")

    translated = await _service(db_session_manager, ai).handle(
        _user(), "new", "en", "ja"
    )

    assert translated == "新しい訳"
    rows = await _histories(db_session_manager)
    owner_rows = [row for row in rows if row.owner_id == TEST_USER_UUID]
    assert len(owner_rows) == 60
    assert UUID(int=1) not in {row.id for row in owner_rows}
    inserted = next(row for row in owner_rows if row.source_text == "new")
    assert inserted.translation == "新しい訳"
    assert sum(row.owner_id == OTHER_USER_UUID for row in rows) == 1


async def test_translate_service_rolls_back_pruning_when_insert_fails(
    db_session_manager: DbSessionManager,
    ai: AiApiFake,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    original_ids = {UUID(int=index + 1) for index in range(60)}
    async with db_session_manager.transaction() as session:
        session.add_all([_history(index) for index in range(60)])
    create_writer = CreateTranslationHistoryWriter()

    async def fail_insert(*args: object, **kwargs: object) -> None:
        raise RuntimeError("force history insert failure")

    monkeypatch.setattr(create_writer, "handle", fail_insert)
    _queue_translation(ai)

    with pytest.raises(RuntimeError, match="force history insert failure"):
        await _service(db_session_manager, ai, create_writer).handle(
            _user(), "new", "en", "ja"
        )

    rows = await _histories(db_session_manager)
    assert {row.id for row in rows} == original_ids
