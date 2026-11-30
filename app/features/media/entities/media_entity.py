from dataclasses import dataclass
from enum import IntEnum

from app.database import MediaRecord


class MediaType(IntEnum):
    IMAGE = 0
    VIDEO = 1


@dataclass
class Media:
    id: str
    name: str
    type: MediaType
    storage_path: str
    thumbnail_path: str | None

    @classmethod
    def from_db_record(cls, record: MediaRecord) -> Media:
        return cls(
            id=str(record.id),
            name=record.name,
            type=MediaType(record.type),
            storage_path=record.storage_path,
            thumbnail_path=record.thumbnail_path,
        )

    @property
    def is_video(self) -> bool:
        return self.type == MediaType.VIDEO

    @property
    def is_image(self) -> bool:
        return self.type == MediaType.IMAGE
