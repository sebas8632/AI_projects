from typing import ClassVar

from pydantic import BaseModel, Field

from app.application.contracts import StrictModel
from app.application.ports import ExchangeRateProvider
from app.application.tools.base import Tool


class GetExchangeRateArgs(StrictModel):
    base: str = Field(pattern=r"^[A-Z]{3}$", description="Base currency, ISO 4217 code (e.g. USD).")
    target: str = Field(
        pattern=r"^[A-Z]{3}$", description="Target currency, ISO 4217 code (e.g. COP)."
    )


class ExchangeRateTool(Tool):
    name: ClassVar[str] = "get_exchange_rate"
    description: ClassVar[str] = "Gets the current exchange rate between two ISO 4217 currencies."
    args_model: ClassVar[type[BaseModel]] = GetExchangeRateArgs

    def __init__(self, provider: ExchangeRateProvider) -> None:
        self._provider = provider

    async def run(self, args: BaseModel) -> BaseModel:
        assert isinstance(args, GetExchangeRateArgs)
        return await self._provider.get_rate(args.base, args.target)
