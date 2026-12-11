from typing import Literal

import httpx
from pydantic import BaseModel, ValidationError

from app.application.ports import ExchangeRateProvider
from app.domain.errors import ExchangeRateUnavailableError
from app.domain.models import ExchangeRate


class ErApiResponse(BaseModel):
    """External DTO for open.er-api.com. It is not a domain model."""

    result: Literal["success"]
    base_code: str
    time_last_update_utc: str
    rates: dict[str, float]


class ErApiExchangeRateProvider(ExchangeRateProvider):
    def __init__(self, http: httpx.AsyncClient) -> None:
        self._http = http

    async def get_rate(self, base: str, target: str) -> ExchangeRate:
        try:
            response = await self._http.get(f"/latest/{base}")
            response.raise_for_status()
            data = ErApiResponse.model_validate(response.json())
        except (httpx.HTTPError, ValidationError, ValueError) as exc:
            raise ExchangeRateUnavailableError("Exchange rate provider failed") from exc

        if target not in data.rates:
            raise ExchangeRateUnavailableError(f"Currency {target} is not supported")

        return ExchangeRate(
            base=data.base_code,
            target=target,
            rate=data.rates[target],
            as_of=data.time_last_update_utc,
        )
