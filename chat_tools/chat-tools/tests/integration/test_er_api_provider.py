import httpx
import pytest
import respx

from app.domain.errors import ExchangeRateUnavailableError
from app.infrastructure.fx.er_api_provider import ErApiExchangeRateProvider

BASE_URL = "https://fx.test/v6"


@pytest.fixture
async def provider():
    async with httpx.AsyncClient(base_url=BASE_URL, timeout=1.0) as http:
        yield ErApiExchangeRateProvider(http)


@respx.mock
async def test_valid_response(provider):
    respx.get(f"{BASE_URL}/latest/USD").mock(
        return_value=httpx.Response(
            200,
            json={
                "result": "success",
                "base_code": "USD",
                "time_last_update_utc": "Fri, 11 Dec 2026 00:02:31 +0000",
                "rates": {"COP": 4000.5},
            },
        )
    )
    rate = await provider.get_rate("USD", "COP")
    assert (rate.base, rate.target, rate.rate) == ("USD", "COP", 4000.5)
    assert rate.as_of == "Fri, 11 Dec 2026 00:02:31 +0000"


@respx.mock
async def test_error_result_raises(provider):
    respx.get(f"{BASE_URL}/latest/XXX").mock(
        return_value=httpx.Response(200, json={"result": "error", "error-type": "unsupported-code"})
    )
    with pytest.raises(ExchangeRateUnavailableError):
        await provider.get_rate("XXX", "COP")


@respx.mock
async def test_missing_target_currency(provider):
    respx.get(f"{BASE_URL}/latest/USD").mock(
        return_value=httpx.Response(
            200,
            json={
                "result": "success",
                "base_code": "USD",
                "time_last_update_utc": "x",
                "rates": {"EUR": 0.9},
            },
        )
    )
    with pytest.raises(ExchangeRateUnavailableError, match="Currency COP is not supported"):
        await provider.get_rate("USD", "COP")


@respx.mock
async def test_http_500(provider):
    respx.get(f"{BASE_URL}/latest/USD").mock(return_value=httpx.Response(500))
    with pytest.raises(ExchangeRateUnavailableError):
        await provider.get_rate("USD", "COP")


@respx.mock
async def test_timeout(provider):
    respx.get(f"{BASE_URL}/latest/USD").mock(side_effect=httpx.ConnectTimeout("slow"))
    with pytest.raises(ExchangeRateUnavailableError):
        await provider.get_rate("USD", "COP")
