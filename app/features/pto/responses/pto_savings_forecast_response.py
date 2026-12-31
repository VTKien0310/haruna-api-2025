from datetime import date

from pydantic import BaseModel, Field

from app.core import BinaryFlag
from app.features.pto.responses import PtoUsageRate


class PtoSavingsForecastResponse(BaseModel):
    year: int = Field(description="Calendar year covered by this forecast.")
    as_of: date = Field(description="Today's date in Asia/Ho_Chi_Minh.")
    window_start: date = Field(
        description="First date included in the usage window, no earlier than January 1."
    )
    elapsed_workdays: float = Field(
        description="Scheduled workdays from the window start through yesterday; shifts count as half days."
    )
    remaining_workdays: float = Field(
        description="Scheduled workdays from today or the window start through December 31; shifts count as half days."
    )
    total_budget: int = Field(
        description="Original annual, seniority, and extended PTO budget in minutes."
    )
    used: int = Field(
        description="Net PTO usage to date in minutes, counting only leave dated on or before today."
    )
    remaining_balance: int = Field(
        description="Current budget remaining in minutes after all committed leave, including future booked leave; may be negative."
    )
    average_usage: PtoUsageRate = Field(
        description="Average PTO usage rate to date based on elapsed scheduled workdays."
    )
    projected_year_end_balance: int = Field(
        description="Projected PTO balance in minutes on December 31 at the current usage rate."
    )
    target_balance: int = Field(
        description="PTO balance in minutes that you want to retain on December 31."
    )
    on_track: BinaryFlag = Field(
        description="1 when the projected year-end balance meets the target; otherwise 0."
    )
    target_reachable: BinaryFlag = Field(
        description="1 when the current remaining balance meets the target; otherwise 0."
    )
    budget_exhausted: BinaryFlag = Field(
        description="1 when the current remaining balance is already negative; otherwise 0."
    )
    recommended_usage: PtoUsageRate = Field(
        description="Maximum usage rate for leave not yet booked that preserves the target balance."
    )
