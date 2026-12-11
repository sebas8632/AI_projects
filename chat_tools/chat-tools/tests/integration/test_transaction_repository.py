import os
from datetime import date
from decimal import Decimal

import pytest

from app.infrastructure.db.session import create_engine, create_session_factory
from app.infrastructure.db.transaction_repository import SqlAlchemyTransactionRepository

pytestmark = pytest.mark.integration

DEFAULT_URL = "postgresql+asyncpg://app:app@localhost:5433/chat_tools"


@pytest.fixture
async def repository():
    engine = create_engine(os.environ.get("TEST_DATABASE_URL", DEFAULT_URL))
    factory = create_session_factory(engine)
    async with factory() as session:
        yield SqlAlchemyTransactionRepository(session)
    await engine.dispose()


async def test_food_total_in_november(repository):
    summary = await repository.summarize_spending(date(2026, 11, 1), date(2026, 11, 30), "comida")
    assert [t.category for t in summary.totals] == ["comida"]
    assert summary.grand_total_cop == Decimal("281000")


async def test_no_category_groups_all(repository):
    summary = await repository.summarize_spending(date(2026, 11, 1), date(2026, 11, 30), None)
    assert {t.category for t in summary.totals} == {"comida", "transporte", "servicios", "ocio"}
    assert summary.grand_total_cop == sum((t.total_cop for t in summary.totals), Decimal(0))


async def test_empty_range(repository):
    summary = await repository.summarize_spending(date(2020, 1, 1), date(2020, 1, 31), None)
    assert summary.totals == []
    assert summary.grand_total_cop == 0
