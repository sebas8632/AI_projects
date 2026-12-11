from datetime import date
from decimal import Decimal

import pytest

from app.application.tools.spending import QuerySpendingArgs, QuerySpendingTool
from app.domain.errors import SpendingQueryError
from app.domain.models import CategoryTotal, SpendingSummary
from tests.fakes import FakeTransactionRepository

SUMMARY = SpendingSummary(
    start_date=date(2026, 11, 1),
    end_date=date(2026, 11, 30),
    totals=[CategoryTotal(category="comida", count=2, total_cop=Decimal("281000"))],
    grand_total_cop=Decimal("281000"),
)


async def test_delegates_to_repository_and_returns_result():
    repo = FakeTransactionRepository(summary=SUMMARY)
    args = QuerySpendingArgs(
        start_date=date(2026, 11, 1), end_date=date(2026, 11, 30), category="comida"
    )
    result = await QuerySpendingTool(repo).run(args)
    assert result == SUMMARY
    assert repo.calls == [(date(2026, 11, 1), date(2026, 11, 30), "comida")]


async def test_propagates_domain_errors():
    repo = FakeTransactionRepository(exception=SpendingQueryError("boom"))
    args = QuerySpendingArgs(
        start_date=date(2026, 11, 1), end_date=date(2026, 11, 30), category=None
    )
    with pytest.raises(SpendingQueryError):
        await QuerySpendingTool(repo).run(args)
