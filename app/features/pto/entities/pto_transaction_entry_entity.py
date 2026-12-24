from dataclasses import dataclass
from datetime import date, time

from app.features.pto.entities.pto_affect_entry_entity import PtoAffectEntryType


@dataclass(frozen=True)
class PtoTransactionEntry:
    """The attendance entry a PTO transaction belongs to."""

    affect_entry_id: str
    entry_type: PtoAffectEntryType
    date: date
    # time_off_entries.type or work_time_entries.time (shift), when applicable.
    period: int | None = None
    start: time | None = None
    end: time | None = None
