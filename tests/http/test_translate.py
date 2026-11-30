import json

from fastapi.testclient import TestClient
from sqlmodel import select

from app.database import DbSessionManager, TranslationHistoryRecord
from tests.factories.database_records import TEST_USER_ID, TEST_USER_UUID
from tests.fakes.ai import AiApiFake
from tests.fakes.sqlite_supabase import SqliteSupabasePort


async def test_translate_persists_history_through_the_database_backed_route(
    db_client: TestClient,
    db_session_manager: DbSessionManager,
    supabase: SqliteSupabasePort,
    ai: AiApiFake,
) -> None:
    supabase.auth().register("token-1", user_id=TEST_USER_ID)
    ai.queue_chat_completion(
        {
            "choices": [
                {"message": {"content": json.dumps({"translated_text": "こんにちは"})}}
            ]
        }
    )

    response = db_client.post(
        "/api/translation/translate",
        json={
            "source_text": "hello",
            "source_language": "en",
            "target_language": "ja",
        },
        headers={"Authorization": "Bearer token-1"},
    )

    assert response.status_code == 200
    assert response.json() == {
        "ok": True,
        "content": {"translated_text": "こんにちは"},
    }
    async with db_session_manager.session() as session:
        rows = (await session.exec(select(TranslationHistoryRecord))).all()
    assert len(rows) == 1
    assert rows[0].owner_id == TEST_USER_UUID
    assert rows[0].source_text == "hello"
    assert rows[0].translation == "こんにちは"
