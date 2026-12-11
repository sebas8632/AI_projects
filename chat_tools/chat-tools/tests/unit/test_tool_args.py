from datetime import date

import openai
import pytest
from pydantic import ValidationError

from app.application.tools.exchange_rate import GetExchangeRateArgs
from app.application.tools.spending import QuerySpendingArgs


def test_rejects_invalid_currency():
    with pytest.raises(ValidationError):
        GetExchangeRateArgs(base="pesos", target="COP")


def test_accepts_valid_currencies():
    args = GetExchangeRateArgs(base="USD", target="COP")
    assert (args.base, args.target) == ("USD", "COP")


def test_rejects_inverted_date_range():
    with pytest.raises(ValidationError, match="end_date must be >= start_date"):
        QuerySpendingArgs(start_date=date(2026, 11, 30), end_date=date(2026, 11, 1), category=None)


def test_accepts_null_category():
    args = QuerySpendingArgs(
        start_date=date(2026, 11, 1), end_date=date(2026, 11, 30), category=None
    )
    assert args.category is None


def test_category_is_required_even_if_nullable():
    with pytest.raises(ValidationError):
        QuerySpendingArgs.model_validate({"start_date": "2026-11-01", "end_date": "2026-11-30"})


def test_rejects_extra_fields():
    with pytest.raises(ValidationError):
        GetExchangeRateArgs.model_validate({"base": "USD", "target": "COP", "x": 1})


@pytest.mark.parametrize("model", [QuerySpendingArgs, GetExchangeRateArgs])
def test_generated_schema_is_strict(model):
    function = openai.pydantic_function_tool(model, name="t", description="d")["function"]
    parameters = function["parameters"]
    assert function["strict"] is True
    assert parameters["additionalProperties"] is False
    assert set(parameters["required"]) == set(model.model_fields)
