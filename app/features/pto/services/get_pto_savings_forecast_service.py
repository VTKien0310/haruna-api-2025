from typing import Annotated

from fastapi import Depends

from app.features.pto.services import (
    CalculatePtoSavingsForecastServiceDep,
    LoadPtoForecastInputsServiceDep,
    PtoSavingsForecast,
)


class GetPtoSavingsForecastService:
    def __init__(
        self,
        load_forecast_inputs_service: LoadPtoForecastInputsServiceDep,
        calculate_savings_forecast_service: CalculatePtoSavingsForecastServiceDep,
    ) -> None:
        self.__load_forecast_inputs_service = load_forecast_inputs_service
        self.__calculate_savings_forecast_service = calculate_savings_forecast_service

    async def handle(self, user_id: str, target_balance: int) -> PtoSavingsForecast:
        inputs = await self.__load_forecast_inputs_service.handle(user_id)
        return self.__calculate_savings_forecast_service.handle(
            inputs.bank,
            inputs.transactions,
            inputs.today,
            inputs.window_start,
            inputs.scheduled_shifts_by_date,
            target_balance,
            inputs.entries_by_transaction_id,
        )


GetPtoSavingsForecastServiceDep = Annotated[GetPtoSavingsForecastService, Depends()]
