from datetime import date
from decimal import Decimal

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.application.ports import TransactionRepository
from app.domain.errors import SpendingQueryError
from app.domain.models import Category, CategoryTotal, SpendingSummary

# Fixed, parameterized SQL: the LLM never writes SQL and values are never interpolated.
# The double CAST is needed because asyncpg cannot infer the type of a NULL parameter.
_SUMMARY_SQL = text("""
    SELECT category, COUNT(*) AS count, COALESCE(SUM(amount_cop), 0) AS total_cop
    FROM transactions
    WHERE occurred_on BETWEEN :start AND :end
      AND (CAST(:category AS text) IS NULL OR category = CAST(:category AS text))
    GROUP BY category
    ORDER BY total_cop DESC
""")


class SqlAlchemyTransactionRepository(TransactionRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def summarize_spending(
        self, start_date: date, end_date: date, category: Category | None
    ) -> SpendingSummary:
        try:
            result = await self._session.execute(
                _SUMMARY_SQL,
                {"start": start_date, "end": end_date, "category": category},
            )
            rows = result.mappings().all()
        except SQLAlchemyError as exc:
            raise SpendingQueryError("Failed to query spending") from exc

        totals = [CategoryTotal.model_validate(dict(row)) for row in rows]
        return SpendingSummary(
            start_date=start_date,
            end_date=end_date,
            totals=totals,
            grand_total_cop=sum((t.total_cop for t in totals), Decimal(0)),
        )
