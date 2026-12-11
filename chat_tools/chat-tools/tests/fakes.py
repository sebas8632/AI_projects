from collections.abc import Sequence
from datetime import date

from app.application.contracts import LLMTurn, Message, ToolDefinition
from app.application.ports import ExchangeRateProvider, LLMClient, TransactionRepository
from app.domain.models import Category, ExchangeRate, SpendingSummary


class FakeLLMClient(LLMClient):
    """Returns the scripted turns in order and records every call it receives."""

    def __init__(self, turns: list[LLMTurn]) -> None:
        self._turns = list(turns)
        self.calls: list[tuple[list[Message], list[ToolDefinition]]] = []

    async def complete(
        self, messages: Sequence[Message], tools: Sequence[ToolDefinition]
    ) -> LLMTurn:
        # Snapshot the history: the agent keeps mutating its own list.
        self.calls.append((list(messages), list(tools)))
        if not self._turns:
            raise AssertionError("FakeLLMClient ran out of scripted turns")
        return self._turns.pop(0)


class FakeTransactionRepository(TransactionRepository):
    def __init__(
        self, summary: SpendingSummary | None = None, exception: Exception | None = None
    ) -> None:
        self._summary = summary
        self._exception = exception
        self.calls: list[tuple[date, date, Category | None]] = []

    async def summarize_spending(
        self, start_date: date, end_date: date, category: Category | None
    ) -> SpendingSummary:
        self.calls.append((start_date, end_date, category))
        if self._exception is not None:
            raise self._exception
        assert self._summary is not None, "FakeTransactionRepository needs a summary"
        return self._summary


class FakeExchangeRateProvider(ExchangeRateProvider):
    def __init__(
        self, rate: ExchangeRate | None = None, exception: Exception | None = None
    ) -> None:
        self._rate = rate
        self._exception = exception
        self.calls: list[tuple[str, str]] = []

    async def get_rate(self, base: str, target: str) -> ExchangeRate:
        self.calls.append((base, target))
        if self._exception is not None:
            raise self._exception
        assert self._rate is not None, "FakeExchangeRateProvider needs a rate"
        return self._rate
