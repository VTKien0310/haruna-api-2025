from pydantic import BaseModel, Field


class CreatePtoSavingsForecastRequest(BaseModel):
    target_balance: int = Field(
        ge=0,
        description="PTO balance to retain on December 31, in minutes.",
    )
