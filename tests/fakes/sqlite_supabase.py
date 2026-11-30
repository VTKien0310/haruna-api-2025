from dataclasses import dataclass
from datetime import datetime, timezone
from types import SimpleNamespace

from tests.support.isolation import unexpected_interaction


@dataclass
class AuthUser:
    id: str
    aud: str
    created_at: datetime


class AuthFake:
    def __init__(self) -> None:
        self._users: dict[str, AuthUser | None] = {}

    def register(self, token: str, user_id: str = "user-1") -> AuthUser:
        user = AuthUser(
            id=user_id,
            aud="authenticated",
            created_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
        )
        self._users[token] = user
        return user

    def reject(self, token: str) -> None:
        self._users[token] = None

    def get_user(self, token: str) -> SimpleNamespace | None:
        if token not in self._users:
            unexpected_interaction("Supabase auth get_user")
        user = self._users[token]
        if user is None:
            return None
        return SimpleNamespace(user=user)

    def registered_user(self, token: str) -> AuthUser | None:
        return self._users.get(token)


class StorageBucket:
    def __init__(self, bucket: str) -> None:
        self._bucket = bucket
        self._files: dict[str, bytes] = {}

    def upload(
        self, path: str, file: bytes, file_options: dict[str, str] | None = None
    ) -> None:
        self._files[path] = file

    def download(self, path: str) -> bytes:
        if path not in self._files:
            unexpected_interaction(f"storage download of missing object {path}")
        return self._files[path]

    def list(
        self, path: str, options: dict[str, object] | None = None
    ) -> list[dict[str, str]]:
        options = options or {}
        search = options.get("search")
        prefix = path.strip("/")
        names = []
        for key in self._files:
            if key == prefix:
                name = key
            elif key.startswith(f"{prefix}/"):
                name = key[len(prefix) + 1 :]
            else:
                continue
            if "/" in name:
                continue
            if isinstance(search, str) and search not in name:
                continue
            names.append(name)

        sort_by = options.get("sortBy")
        reverse = False
        if isinstance(sort_by, dict) and sort_by.get("order") == "desc":
            reverse = True
        names.sort(reverse=reverse)

        offset = options.get("offset")
        limit = options.get("limit")
        start = offset if isinstance(offset, int) else 0
        if isinstance(limit, int):
            names = names[start : start + limit]
        elif start:
            names = names[start:]
        return [{"name": name} for name in names]

    def create_signed_url(self, path: str, expires_in: int) -> dict[str, str]:
        if path not in self._files:
            unexpected_interaction(f"storage signed URL for missing object {path}")
        return {
            "signedUrl": (
                f"https://storage.invalid/{self._bucket}/{path}?expires={expires_in}"
            )
        }


class SqliteSupabasePort:
    """Supabase stand-in: authentication and object storage in memory."""

    def __init__(self) -> None:
        self._auth = AuthFake()
        self._storage = {
            "medias": StorageBucket("medias"),
            "resized": StorageBucket("resized"),
            "thumbnails": StorageBucket("thumbnails"),
        }

    def storage_media(self) -> StorageBucket:
        return self._storage["medias"]

    def storage_resized(self) -> StorageBucket:
        return self._storage["resized"]

    def storage_thumbnails(self) -> StorageBucket:
        return self._storage["thumbnails"]

    def auth(self) -> AuthFake:
        return self._auth
