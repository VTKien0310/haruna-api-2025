from uuid import UUID, uuid4

import pytest

from app.database import DbSessionManager
from app.features.media.data import FindMediaByIdReader
from app.features.media.entities import MediaType
from tests.factories.database_records import (
    TEST_MEDIA_ID,
    TEST_USER_ID,
    make_media_record,
)

OTHER_UPLOADER_ID = UUID("88888888-8888-4888-8888-888888888888")


async def test_find_media_by_id_returns_the_owned_record(
    db_session_manager: DbSessionManager,
) -> None:
    async with db_session_manager.transaction() as session:
        session.add(make_media_record(type=int(MediaType.IMAGE)))

    async with db_session_manager.session() as session:
        media = await FindMediaByIdReader().handle(
            session, str(TEST_MEDIA_ID), TEST_USER_ID
        )

    assert media is not None
    assert media.id == str(TEST_MEDIA_ID)
    assert media.name == "photo.jpg"
    assert media.type == MediaType.IMAGE
    assert media.storage_path == f"{TEST_MEDIA_ID}/photo.jpg"
    assert media.thumbnail_path is None


@pytest.mark.parametrize("uploader_id", [OTHER_UPLOADER_ID, None])
async def test_find_media_by_id_rejects_foreign_and_unowned_records(
    db_session_manager: DbSessionManager,
    uploader_id: UUID | None,
) -> None:
    async with db_session_manager.transaction() as session:
        session.add(make_media_record(uploader_id=uploader_id))

    async with db_session_manager.session() as session:
        media = await FindMediaByIdReader().handle(
            session, str(TEST_MEDIA_ID), TEST_USER_ID
        )

    assert media is None


@pytest.mark.parametrize("media_id", [str(uuid4()), "missing"])
async def test_find_media_by_id_returns_none_for_missing_or_malformed_ids(
    db_session_manager: DbSessionManager,
    media_id: str,
) -> None:
    async with db_session_manager.session() as session:
        media = await FindMediaByIdReader().handle(session, media_id, TEST_USER_ID)

    assert media is None
