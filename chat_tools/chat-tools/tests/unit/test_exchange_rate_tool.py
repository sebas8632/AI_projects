import pytest

from app.application.tools.exchange_rate import ExchangeRateTool, GetExchangeRateArgs
from app.domain.errors import ExchangeRateUnavailableError
from app.domain.models import ExchangeRate
from tests.fakes import FakeExchangeRateProvider


async def test_delegates_to_provider_and_returns_result():
    rate = ExchangeRate(base="USD", target="COP", rate=4000.0, as_of="today")
    provider = FakeExchangeRateProvider(rate=rate)
    result = await ExchangeRateTool(provider).run(GetExchangeRateArgs(base="USD", target="COP"))
    assert result == rate
    assert provider.calls == [("USD", "COP")]


async def test_propagates_domain_errors():
    provider = FakeExchangeRateProvider(exception=ExchangeRateUnavailableError("down"))
    with pytest.raises(ExchangeRateUnavailableError):
        await ExchangeRateTool(provider).run(GetExchangeRateArgs(base="USD", target="COP"))
