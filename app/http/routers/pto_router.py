from typing import Annotated

from fastapi import APIRouter, Path, status

from app.core import error_response
from app.features.authentication.guards import (
    AuthenticatedGuardDep,
    CurrentAuthenticatedUserDep,
)
from app.features.pto.entities import PtoBank
from app.features.pto.requests import CreatePtoSavingsForecastRequest
from app.features.pto.responses import (
    PtoSavingsForecastResponse,
    PtoUsageForecastResponse,
)
from app.features.pto.services import (
    GetOrCreatePtoBankServiceDep,
    GetPtoSavingsForecastServiceDep,
    GetPtoUsageForecastServiceDep,
)

router = APIRouter(prefix="/pto", tags=["pto"], dependencies=[AuthenticatedGuardDep])


@router.put(
    "/banks/{year}",
    summary="PUT /api/pto/banks/{year}",
    description=(
        "Return the caller's PTO bank for the given year, creating the current-year bank when it is missing.\n\n"
        "Auth: bearer token via AuthenticatedGuardDep.\n\n"
        "Path: year is the calendar year of the bank. Balances (annual_balance, extended_balance, "
        "seniority_balance) are stored in minutes. One work day is 480 minutes.\n\n"
        "Responses:\n"
        "- 200: the PTO bank\n"
        "- 401: unauthorized when the bearer token is missing or rejected\n"
        "- 404: pto_bank_not_found when a past year has no bank; profile_not_found when the user has no profile\n"
        "- 422: validation_error when year is not an integer\n"
    ),
    responses={
        status.HTTP_404_NOT_FOUND: error_response(
            "A past year has no bank (pto_bank_not_found), or the user has no profile (profile_not_found).",
            "pto_bank_not_found",
            "profile_not_found",
        ),
    },
)
async def put_pto_bank(
    year: Annotated[
        int,
        Path(description="Calendar year of the PTO bank to view or create"),
    ],
    user: CurrentAuthenticatedUserDep,
    get_or_create_service: GetOrCreatePtoBankServiceDep,
) -> PtoBank:
    return await get_or_create_service.handle(user.id, year)


@router.get(
    "/banks/current/forecast",
    summary="GET /api/pto/banks/current/forecast",
    description=(
        "Return the caller's current-year PTO usage averages and projected December 31 balance, "
        "using net PTO transactions and scheduled workdays. A sustainable usage rate is included "
        "when the projection is negative.\n\n"
        "Auth: bearer token via AuthenticatedGuardDep.\n\n"
        "Responses:\n"
        "- 200: the current-year PTO usage forecast in minutes\n"
        "- 401: unauthorized when the bearer token is missing or rejected\n"
        "- 404: profile_not_found when the caller has no profile; pto_bank_not_found when the caller has no current-year bank\n"
        "- 422: validation_error when request or dependency inputs are invalid\n"
    ),
    responses={
        status.HTTP_404_NOT_FOUND: error_response(
            "The caller's profile was not found (profile_not_found), or the caller has no current-year PTO bank (pto_bank_not_found).",
            "profile_not_found",
            "pto_bank_not_found",
        ),
    },
)
async def get_pto_usage_forecast(
    user: CurrentAuthenticatedUserDep,
    get_forecast_service: GetPtoUsageForecastServiceDep,
) -> PtoUsageForecastResponse:
    forecast = await get_forecast_service.handle(user.id)
    return PtoUsageForecastResponse.model_validate(forecast, from_attributes=True)


@router.post(
    "/banks/current/savings-forecast",
    status_code=status.HTTP_200_OK,
    summary="POST /api/pto/banks/current/savings-forecast",
    description=(
        "Return the caller's current-year PTO forecast for a target balance in minutes. "
        "The response reports whether the target is reachable from the current balance and "
        "the maximum rate for leave that is not yet booked. Future booked leave is already "
        "deducted from the remaining balance.\n\n"
        "Auth: bearer token via AuthenticatedGuardDep.\n\n"
        "Body: target_balance is the number of PTO minutes to keep on December 31; it must "
        "be an integer greater than or equal to 0.\n\n"
        "Responses:\n"
        "- 200: the current-year savings forecast in minutes; an unreachable target has a "
        "recommended usage rate of 0\n"
        "- 401: unauthorized when the bearer token is missing or rejected\n"
        "- 404: profile_not_found when the caller has no profile; pto_bank_not_found when "
        "the caller has no current-year bank\n"
        "- 422: validation_error when target_balance is missing, negative, or not an integer"
    ),
    responses={
        status.HTTP_404_NOT_FOUND: error_response(
            "The caller's profile was not found (profile_not_found), or the caller has no current-year PTO bank (pto_bank_not_found).",
            "profile_not_found",
            "pto_bank_not_found",
        ),
    },
)
async def create_pto_savings_forecast(
    request: CreatePtoSavingsForecastRequest,
    user: CurrentAuthenticatedUserDep,
    get_savings_forecast_service: GetPtoSavingsForecastServiceDep,
) -> PtoSavingsForecastResponse:
    forecast = await get_savings_forecast_service.handle(
        user.id, request.target_balance
    )
    return PtoSavingsForecastResponse.model_validate(forecast, from_attributes=True)
