import httpx
import pytest
import respx
from pydantic import ValidationError

from app.schemas import GetExchangeRateArgs, QuerySpendingArgs
from app.tools.fx import ExchangeRateTool


def test_rejects_invalid_currency():
    with pytest.raises(ValidationError):
        GetExchangeRateArgs.model_validate({"base": "pesos", "target": "USD"})


def test_rejects_inverted_date_range():
    with pytest.raises(ValidationError):
        QuerySpendingArgs.model_validate(
            {"start_date": "2026-12-01", "end_date": "2026-11-01", "category": None}
        )


@respx.mock
async def test_fx_validates_external_response():
    respx.get("https://open.er-api.com/v6/latest/COP").mock(
        return_value=httpx.Response(
            200,
            json={
                "result": "success",
                "base_code": "COP",
                "time_last_update_utc": "Thu, 10 Dec 2026 00:00:01 +0000",
                "rates": {"USD": 0.00025},
            },
        )
    )
    async with httpx.AsyncClient(base_url="https://open.er-api.com/v6") as http:
        result = await ExchangeRateTool(http).run(
            GetExchangeRateArgs(base="COP", target="USD")
        )
    assert result.rate == 0.00025