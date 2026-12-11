import pytest

from app.application.tools import ToolRegistry
from app.application.tools.exchange_rate import ExchangeRateTool, GetExchangeRateArgs
from app.application.tools.spending import QuerySpendingArgs, QuerySpendingTool
from tests.fakes import FakeExchangeRateProvider, FakeTransactionRepository


def _registry() -> ToolRegistry:
    return ToolRegistry(
        [
            QuerySpendingTool(FakeTransactionRepository()),
            ExchangeRateTool(FakeExchangeRateProvider()),
        ]
    )


def test_definitions_are_generated_from_tools():
    definitions = _registry().definitions()
    assert [d.name for d in definitions] == ["query_spending", "get_exchange_rate"]
    assert definitions[0].args_model is QuerySpendingArgs
    assert definitions[1].args_model is GetExchangeRateArgs
    assert all(d.description for d in definitions)


def test_rejects_duplicate_tools():
    provider = FakeExchangeRateProvider()
    with pytest.raises(ValueError, match="Duplicate tool: get_exchange_rate"):
        ToolRegistry([ExchangeRateTool(provider), ExchangeRateTool(provider)])


def test_get_returns_tool_or_none():
    registry = _registry()
    assert registry.get("query_spending") is not None
    assert registry.get("missing") is None
