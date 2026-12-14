from unittest.mock import create_autospec
from uuid import UUID

from sqlalchemy.dialects import postgresql
from sqlmodel.ext.asyncio.session import AsyncSession

from app.features.translation.data import LockTranslationHistoryOwnerWriter


async def test_postgres_lock_uses_a_translation_namespace_and_normalized_owner() -> (
    None
):
    session = create_autospec(AsyncSession, instance=True)
    session.get_bind.return_value.dialect.name = "postgresql"
    owner_id = "ABCDEFAB-CDEF-4ABC-8DEF-ABCDEFABCDEF"

    await LockTranslationHistoryOwnerWriter().handle(session, owner_id)

    session.exec.assert_awaited_once()
    session.execute.assert_not_called()
    statement = session.exec.call_args.args[0]
    compiled = statement.compile(dialect=postgresql.dialect())
    sql = str(compiled)
    assert "pg_advisory_xact_lock" in sql
    assert "hashtext" in sql
    assert str(UUID(owner_id)) not in sql
    assert set(compiled.params.values()) == {0x5452414E, str(UUID(owner_id))}


async def test_sqlite_does_not_execute_a_postgres_lock() -> None:
    session = create_autospec(AsyncSession, instance=True)
    session.get_bind.return_value.dialect.name = "sqlite"

    await LockTranslationHistoryOwnerWriter().handle(
        session, "abcdefab-cdef-4abc-8def-abcdefabcdef"
    )

    session.exec.assert_not_called()
    session.execute.assert_not_called()
