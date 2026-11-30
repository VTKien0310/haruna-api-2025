from datetime import date, datetime, time as dt_time, timezone
from uuid import UUID, uuid4

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Column,
    DateTime,
    Identity,
    Integer,
    MetaData,
    SmallInteger,
    Text,
    Time,
    UniqueConstraint,
)
from sqlmodel import Field, SQLModel

from app.core.config import settings

model_common_metadata = MetaData(schema=settings.DB_SCHEMA or None)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class MediaRecord(SQLModel, table=True):
    metadata = model_common_metadata
    __tablename__ = "medias"

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    uploader_id: UUID | None = Field(default=None)
    name: str = Field(sa_column=Column(Text, nullable=False))
    mime: str
    size: int = Field(sa_column=Column(BigInteger, nullable=False))
    type: int = Field(sa_column=Column(SmallInteger, nullable=False))
    storage_path: str = Field(sa_column=Column(Text, nullable=False))
    thumbnail_path: str | None = Field(
        default=None,
        sa_column=Column(Text, nullable=True),
    )
    created_at: datetime = Field(
        default_factory=_utc_now,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )
    updated_at: datetime = Field(
        default_factory=_utc_now,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )


class ProfileRecord(SQLModel, table=True):
    metadata = model_common_metadata
    __tablename__ = "profiles"

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    user_id: UUID | None = Field(default=None, unique=True)
    name: str | None = Field(default=None)
    birth_date: date
    work_start_date: date
    created_at: datetime = Field(
        default_factory=_utc_now,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )
    updated_at: datetime = Field(
        default_factory=_utc_now,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )


class PtoBankRecord(SQLModel, table=True):
    metadata = model_common_metadata
    __tablename__ = "pto_banks"
    __table_args__ = (
        UniqueConstraint(
            "owner_id",
            "year",
            name="pto_banks_owner_id_year_key",
        ),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    owner_id: UUID
    annual_balance: int
    extended_balance: int
    seniority_balance: int
    original_annual_balance: int = Field(default=0)
    original_extended_balance: int = Field(default=0)
    original_seniority_balance: int = Field(default=0)
    year: int
    created_at: datetime = Field(
        default_factory=_utc_now,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )
    updated_at: datetime = Field(
        default_factory=_utc_now,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )


class CheckInEntryRecord(SQLModel, table=True):
    metadata = model_common_metadata
    __tablename__ = "check_in_entries"

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    date: date
    time: dt_time = Field(sa_column=Column(Time, nullable=False))


class TimeOffEntryRecord(SQLModel, table=True):
    metadata = model_common_metadata
    __tablename__ = "time_off_entries"

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    date: date
    type: int = Field(sa_column=Column(SmallInteger, nullable=False))


class RemoteWorkEntryRecord(SQLModel, table=True):
    metadata = model_common_metadata
    __tablename__ = "remote_work_entries"

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    date: date
    type: int = Field(sa_column=Column(SmallInteger, nullable=False))


class WorkTimeEntryRecord(SQLModel, table=True):
    metadata = model_common_metadata
    __tablename__ = "work_time_entries"

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    date: date
    type: int = Field(sa_column=Column(SmallInteger, nullable=False))
    duration: int = Field(sa_column=Column(Integer, nullable=False, default=0))
    time: int = Field(sa_column=Column(SmallInteger, nullable=False, default=0))


class LeaveWorkEntryRecord(SQLModel, table=True):
    metadata = model_common_metadata
    __tablename__ = "leave_work_entries"

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    date: date
    start: dt_time = Field(sa_column=Column(Time, nullable=False))
    end: dt_time = Field(sa_column=Column(Time, nullable=False))


class MissCheckInEntryRecord(SQLModel, table=True):
    metadata = model_common_metadata
    __tablename__ = "miss_check_in_entries"
    __table_args__ = (
        CheckConstraint(
            "penalty >= 0",
            name="miss_check_in_entries_penalty_check",
        ),
    )

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    date: date
    penalty: int = Field(sa_column=Column(Integer, nullable=False))


class PtoAffectEntryRecord(SQLModel, table=True):
    metadata = model_common_metadata
    __tablename__ = "pto_affect_entries"

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    owner_id: UUID
    entry_id: UUID | None = Field(default=None)
    entry_type: str | None = Field(default=None)
    no_deduction: int = Field(
        default=0,
        sa_column=Column(SmallInteger, nullable=False, server_default="0"),
    )
    title: str = Field(
        default="Untitled",
        sa_column=Column(Text, nullable=False, server_default="Untitled"),
    )
    note: str = Field(
        default="",
        sa_column=Column(Text, nullable=False, server_default="''"),
    )
    created_at: datetime = Field(
        default_factory=_utc_now,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )
    updated_at: datetime = Field(
        default_factory=_utc_now,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )


class PtoTransactionRecord(SQLModel, table=True):
    metadata = model_common_metadata
    __tablename__ = "pto_transactions"

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    pto_bank_id: UUID
    entry_id: UUID
    cause: str
    type: int = Field(
        default=0,
        sa_column=Column(SmallInteger, nullable=False, server_default="0"),
    )
    value: int
    exceed_bank_value: int = Field(
        default=0,
        sa_column=Column(Integer, nullable=False, server_default="0"),
    )
    created_at: datetime = Field(
        default_factory=_utc_now,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )


class TranslationHistoryRecord(SQLModel, table=True):
    metadata = model_common_metadata
    __tablename__ = "translation_histories"

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    owner_id: UUID
    source_language: str = Field(sa_column=Column(Text, nullable=False))
    target_language: str = Field(sa_column=Column(Text, nullable=False))
    source_text: str = Field(sa_column=Column(Text, nullable=False))
    translation: str = Field(sa_column=Column(Text, nullable=False))
    created_at: datetime = Field(
        default_factory=_utc_now,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )


class UserSpecialPermissionRecord(SQLModel, table=True):
    metadata = model_common_metadata
    __tablename__ = "user_special_permissions"
    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "permission",
            name="user_special_permissions_user_id_permission_key",
        ),
    )

    id: int | None = Field(
        default=None,
        sa_column=Column(Integer, Identity(always=False), primary_key=True),
    )
    user_id: UUID
    permission: int = Field(sa_column=Column(SmallInteger, nullable=False))
    created_at: datetime = Field(
        default_factory=_utc_now,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )


class WorkdayExceptionRecord(SQLModel, table=True):
    metadata = model_common_metadata
    __tablename__ = "workday_exceptions"

    id: UUID = Field(default_factory=uuid4, primary_key=True)
    type: int = Field(sa_column=Column(SmallInteger, nullable=False))
    date: date
    time: int = Field(sa_column=Column(SmallInteger, nullable=False))
    title: str = Field(default="Untitled", sa_column=Column(Text, nullable=False))
    created_at: datetime = Field(
        default_factory=_utc_now,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )
    updated_at: datetime = Field(
        default_factory=_utc_now,
        sa_column=Column(DateTime(timezone=True), nullable=False),
    )
