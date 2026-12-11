from collections.abc import Sequence
from datetime import date
from typing import Protocol

from app.application.contracts import LLMTurn, Message, ToolDefinition
from app.domain.models import Category, ExchangeRate, SpendingSummary


class TransactionRepository(Protocol):
    async def summarize_spending(
        self, start_date: date, end_date: date, category: Category | None
    ) -> SpendingSummary: ...


class ExchangeRateProvider(Protocol):
    async def get_rate(self, base: str, target: str) -> ExchangeRate: ...


class LLMClient(Protocol):
    async def complete(
        self, messages: Sequence[Message], tools: Sequence[ToolDefinition]
    ) -> LLMTurn: ...
