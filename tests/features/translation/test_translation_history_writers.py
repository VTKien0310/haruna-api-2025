from datetime import datetime, timezone
from uuid import UUID

from sqlmodel import select

from app.database import DbSessionManager, TranslationHistoryRecord
from app.features.translation.data import (
    CreateTranslationHistoryWriter,
    DeleteOldestTranslationHistoriesWriter,
)
from tests.factories.database_records import (
    TEST_USER_ID,
    TEST_USER_UUID,
    make_translation_history_record,
)

OTHER_USER_UUID = UUID("88888888-8888-4888-8888-888888888888")


async def test_create_translation_history_inserts_a_row(
    db_session_manager: DbSessionManager,
) -> None:
    async with db_session_manager.transaction() as session:
        await CreateTranslationHistoryWriter().handle(
            session, TEST_USER_ID, "en", "ja", "hello", "こんにちは"
        )

    async with db_session_manager.session() as session:
        rows = (await session.exec(select(TranslationHistoryRecord))).all()

    assert len(rows) == 1
    assert rows[0].owner_id == TEST_USER_UUID
    assert rows[0].source_language == "en"
    assert rows[0].target_language == "ja"
    assert rows[0].source_text == "hello"
    assert rows[0].translation == "こんにちは"


async def test_delete_oldest_leaves_room_for_the_next_insert_and_preserves_other_owners(
    db_session_manager: DbSessionManager,
) -> None:
    timestamps = [datetime(2026, 1, day, tzinfo=timezone.utc) for day in range(1, 5)]
    records = [
        make_translation_history_record(
            id=UUID(int=index + 1),
            owner_id=OTHER_USER_UUID if index == 3 else TEST_USER_UUID,
            source_text=source_text,
            created_at=timestamps[index],
        )
        for index, source_text in enumerate(("one", "two", "three", "other"))
    ]
    async with db_session_manager.transaction() as session:
        session.add_all(records)

    async with db_session_manager.transaction() as session:
        deleted = await DeleteOldestTranslationHistoriesWriter().handle(
            session, TEST_USER_ID, 2
        )

    async with db_session_manager.session() as session:
        remaining = (
            await session.exec(
                select(TranslationHistoryRecord).order_by(
                    TranslationHistoryRecord.source_text
                )
            )
        ).all()

    assert deleted == 2
    assert [(str(row.owner_id), row.source_text) for row in remaining] == [
        (str(OTHER_USER_UUID), "other"),
        (TEST_USER_ID, "three"),
    ]


async def test_delete_oldest_leaves_rows_within_the_limit(
    db_session_manager: DbSessionManager,
) -> None:
    async with db_session_manager.transaction() as session:
        session.add(make_translation_history_record())

    async with db_session_manager.transaction() as session:
        deleted = await DeleteOldestTranslationHistoriesWriter().handle(
            session, TEST_USER_ID, 2
        )

    async with db_session_manager.session() as session:
        rows = (await session.exec(select(TranslationHistoryRecord))).all()

    assert deleted == 0
    assert len(rows) == 1


async def test_delete_oldest_uses_id_to_break_timestamp_ties(
    db_session_manager: DbSessionManager,
) -> None:
    timestamp = datetime(2026, 1, 1, tzinfo=timezone.utc)
    lower_id = UUID("00000000-0000-4000-8000-000000000001")
    higher_id = UUID("00000000-0000-4000-8000-000000000002")
    async with db_session_manager.transaction() as session:
        session.add_all(
            [
                make_translation_history_record(
                    id=higher_id, source_text="higher", created_at=timestamp
                ),
                make_translation_history_record(
                    id=lower_id, source_text="lower", created_at=timestamp
                ),
            ]
        )

    async with db_session_manager.transaction() as session:
        deleted = await DeleteOldestTranslationHistoriesWriter().handle(
            session, TEST_USER_ID, 2
        )

    async with db_session_manager.session() as session:
        remaining = (await session.exec(select(TranslationHistoryRecord))).all()

    assert deleted == 1
    assert [row.id for row in remaining] == [higher_id]
