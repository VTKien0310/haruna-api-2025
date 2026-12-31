from typing import Annotated

from fastapi import Depends

from app.features.pto.services import (
    CalculatePtoUsageForecastServiceDep,
    LoadPtoForecastInputsServiceDep,
    PtoUsageForecast,
)


class GetPtoUsageForecastService:
    def __init__(
        self,
        load_forecast_inputs_service: LoadPtoForecastInputsServiceDep,
        calculate_forecast_service: CalculatePtoUsageForecastServiceDep,
    ) -> None:
        self.__load_forecast_inputs_service = load_forecast_inputs_service
        self.__calculate_forecast_service = calculate_forecast_service

    async def handle(self, user_id: str) -> PtoUsageForecast:
        inputs = await self.__load_forecast_inputs_service.handle(user_id)
        return self.__calculate_forecast_service.handle(
            inputs.bank,
            inputs.transactions,
            inputs.today,
            inputs.window_start,
            inputs.scheduled_shifts_by_date,
            inputs.entries_by_transaction_id,
        )


GetPtoUsageForecastServiceDep = Annotated[GetPtoUsageForecastService, Depends()]
