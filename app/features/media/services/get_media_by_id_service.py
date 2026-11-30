from typing import Annotated

from fastapi import Depends

from app.database import DbSessionManagerDep
from app.features.media.data import FindMediaByIdReaderDep
from app.features.media.entities import Media


class GetMediaByIdService:
    def __init__(
        self,
        db_session_manager: DbSessionManagerDep,
        find_media_reader: FindMediaByIdReaderDep,
    ) -> None:
        self.__db_session_manager = db_session_manager
        self.__find_media_reader = find_media_reader

    async def handle(self, media_id: str, owner_id: str) -> Media | None:
        async with self.__db_session_manager.session() as session:
            return await self.__find_media_reader.handle(session, media_id, owner_id)


GetMediaByIdServiceDep = Annotated[GetMediaByIdService, Depends()]
