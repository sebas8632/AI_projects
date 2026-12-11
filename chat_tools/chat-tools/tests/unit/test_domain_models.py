from datetime import date
from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.domain.errors import (
    AgentError,
    InvalidLLMOutputError,
    LLMProviderError,
    LLMRefusalError,
    MaxIterationsExceededError,
)
from app.domain.models import CategoryTotal, ExchangeRate, SpendingSummary


def _summary(grand_total: str) -> SpendingSummary:
    return SpendingSummary(
        start_date=date(2026, 11, 1),
        end_date=date(2026, 11, 30),
        totals=[
            CategoryTotal(category="comida", count=2, total_cop=Decimal("281000")),
            CategoryTotal(category="ocio", count=1, total_cop=Decimal("42000")),
        ],
        grand_total_cop=Decimal(grand_total),
    )


def test_spending_summary_accepts_consistent_total():
    assert _summary("323000").grand_total_cop == Decimal("323000")


def test_spending_summary_rejects_inconsistent_total():
    with pytest.raises(ValidationError):
        _summary("1")


def test_spending_summary_allows_empty_totals():
    summary = SpendingSummary(
        start_date=date(2026, 1, 1),
        end_date=date(2026, 1, 2),
        totals=[],
        grand_total_cop=Decimal(0),
    )
    assert summary.totals == []


def test_models_are_immutable():
    rate = ExchangeRate(base="USD", target="COP", rate=4000.0, as_of="today")
    with pytest.raises(ValidationError):
        rate.rate = 1.0


def test_models_forbid_extra_fields():
    with pytest.raises(ValidationError):
        ExchangeRate(base="USD", target="COP", rate=1.0, as_of="x", extra="no")


def test_agent_error_messages():
    errors = [
        (LLMRefusalError("nope"), "The model refused the request: nope"),
        (InvalidLLMOutputError(), "The model did not return a valid final answer"),
        (MaxIterationsExceededError(), "Maximum tool iterations exceeded"),
        (LLMProviderError(), "The LLM provider failed"),
    ]
    for exc, message in errors:
        assert isinstance(exc, AgentError)
        assert str(exc) == message
