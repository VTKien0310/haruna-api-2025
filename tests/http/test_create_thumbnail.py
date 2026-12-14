import io
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.database import DbSessionManager
from tests.factories.database_records import (
    TEST_MEDIA_ID,
    TEST_USER_ID,
    make_media_record,
)
from tests.fakes.sqlite_supabase import SqliteSupabasePort

OTHER_UPLOADER_ID = UUID("88888888-8888-4888-8888-888888888888")


def test_create_thumbnail_rejects_a_missing_token(client: TestClient) -> None:
    response = client.post(
        "/api/medias/media-1/thumbnails",
        json={"width": 8, "height": 8},
    )

    assert response.status_code == 401
    body = response.json()
    assert body["ok"] is False
    assert body["content"]["error"]["code"] == "unauthorized"


async def test_create_thumbnail_reports_missing_media(
    db_client: TestClient, supabase: SqliteSupabasePort
) -> None:
    supabase.auth().register("token-1", user_id=TEST_USER_ID)

    response = db_client.post(
        "/api/medias/missing/thumbnails",
        json={"width": 8, "height": 8},
        headers={"Authorization": "Bearer token-1"},
    )

    assert response.status_code == 404
    body = response.json()
    assert body["ok"] is False
    assert body["content"]["error"]["code"] == "media_not_found"


async def test_create_thumbnail_returns_a_signed_url_for_owned_media(
    db_client: TestClient,
    db_session_manager: DbSessionManager,
    supabase: SqliteSupabasePort,
) -> None:
    supabase.auth().register("token-1", user_id=TEST_USER_ID)
    media = make_media_record()
    async with db_session_manager.transaction() as session:
        session.add(media)
    supabase.storage_media().upload(media.storage_path, _jpeg(40, 20))

    response = db_client.post(
        f"/api/medias/{TEST_MEDIA_ID}/thumbnails",
        json={"width": 16, "height": 8},
        headers={"Authorization": "Bearer token-1"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is True
    assert body["content"]["thumbnail_signed_url"] == (
        f"https://storage.invalid/resized/{TEST_MEDIA_ID}/16x8.jpeg?expires=1800"
    )


@pytest.mark.parametrize("uploader_id", [OTHER_UPLOADER_ID, None])
async def test_create_thumbnail_rejects_foreign_and_unowned_media_before_storage(
    db_client: TestClient,
    db_session_manager: DbSessionManager,
    supabase: SqliteSupabasePort,
    uploader_id: UUID | None,
) -> None:
    supabase.auth().register("token-1", user_id=TEST_USER_ID)
    async with db_session_manager.transaction() as session:
        session.add(make_media_record(uploader_id=uploader_id))

    response = db_client.post(
        f"/api/medias/{TEST_MEDIA_ID}/thumbnails",
        json={"width": 16, "height": 8},
        headers={"Authorization": "Bearer token-1"},
    )

    assert response.status_code == 404
    assert response.json()["content"]["error"]["code"] == "media_not_found"


def _jpeg(width: int, height: int) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (width, height), "red").save(buffer, format="JPEG")
    return buffer.getvalue()
