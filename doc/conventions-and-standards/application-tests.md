# Application tests

Pytest runs the API in memory. No environment file, credential, Docker container, Supabase project, or development server is needed or permitted. Tests that query data use a fresh in-memory async SQLite database through `DbSessionManager`. Supabase Auth, object storage, and AI responses stay in memory.

Commands:

```shell
uv run pytest
uv run pytest tests/features/media
uv run pytest --cov=app --cov-report=term-missing --cov-report=html --cov-report=lcov
```

Coverage includes untested application code and has no percentage gate. HTML and LCOV reports are written to `coverage/` and are Git-ignored.

## Structure

Tests mirror the application under `tests/features/`, `tests/http/`, `tests/database/`, `tests/ports/`, and `tests/architecture/`. `tests/conftest.py` forces `ENVIRONMENT=testing`, dummy Supabase, AI, and database settings, a network block, and a block on constructing the real Supabase client. `tests/support/` holds authentication and isolation helpers. `tests/factories/database_records.py` builds deterministic SQLModel records. `tests/fakes/` holds the Supabase Auth/storage stand-in, the access-token verifier stand-in, and the AI stand-in.

- Name files `test_*.py`. Assert observable success and failure: returned entities, row counts, status codes, and the wrapped `{"ok": ...}` body. Do not test private methods.
- Assert response flags against `1`/`0` and check `type(value) is int`. Python treats `1 == True`, so equality alone can hide a boolean response.
- Direct-database services receive `db_session_manager`, and their readers and writers receive its `AsyncSession` through `handle()`. HTTP tests for these services use `db_client`, which also overrides `get_db_session_manager`.
- Use `client` only for non-database routes or requests rejected before a database query. Use `jwks_db_client` when a real in-memory JWKS verifier and a direct database override are both needed.
- Pass record factories keyword overrides for every column that matters to an assertion. Use valid UUID values and timezone-aware timestamps that match the production schema. Query resulting records through an `AsyncSession`; do not use a separate raw-SQLite table double.
- Execute direct writer calls inside `db_session_manager.transaction()` when a test expects committed rows. Service tests should also exercise rollback and ownership boundaries at the service's session seam.
- Register a bearer token with `supabase.auth().register(token, user_id=...)` before a protected request. `AccessTokenFake` accepts that label and returns `user_id`. `reject(token)` and an unregistered label do not verify, so the API returns 401. Tests of `AccessTokenPort` construct the real JWKS verifier with an in-memory HTTP client.
- Upload storage bytes with `supabase.storage_media()`, `storage_resized()`, or `storage_thumbnails()` before the code downloads them. Queue an AI payload with `ai.queue_chat_completion(...)` before the code calls the model.
- Thumbnail route tests cover owned, foreign-owned, unowned, missing, and malformed media. Translation tests cover owner isolation, deterministic oldest-first pruning, the final 60-row limit after insertion, and rollback when insertion fails after pruning.

## Database

The `db_session_manager` fixture uses `sqlite+aiosqlite:///:memory:` with `StaticPool` and creates tables from SQLModel metadata in that isolated database only. Its transaction tests verify both commit and rollback. Closing the fixture disposes the engine; no test uses the configured PostgreSQL host or credentials.

PostgreSQL advisory-lock tests compile and inspect the lock statement and its bound parameters. They also verify that SQLite does not execute the PostgreSQL-only function. Service tests prove transaction boundaries and query branches, but SQLite does not prove actual PostgreSQL lock serialization.

These tests do not validate hosted migrations, PostgreSQL-specific UUID and timestamp round trips, concurrent locking, row-level security, direct-role grants, production indexes and triggers, or real object storage.

## Network safety

- Real Supabase client construction raises, and the violation is still reported if application code catches the error.
- Outbound sockets and name resolution raise the same way, including any attempted direct PostgreSQL connection.
- Unconfigured storage and AI calls fail the test even when application code catches them. The default HTTP auth double does not call Supabase Auth. Real JWKS tests must not open a socket.
- Only the isolation self-tests may consume an expected guard violation, and they must assert that violation before the test ends.
- Never point tests at a development or production environment file, credential, or database.
