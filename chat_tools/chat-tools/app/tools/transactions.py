from decimal import Decimal

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.schemas import CategoryTotal, QuerySpendingArgs, QuerySpendingResult

# SQL fijo y parametrizado: el LLM nunca escribe SQL.
_SQL = text("""
    SELECT category, COUNT(*) AS count, COALESCE(SUM(amount_cop), 0) AS total_cop
    FROM transactions
    WHERE occurred_on BETWEEN :start AND :end
      AND (CAST(:category AS text) IS NULL OR category = :category)
    GROUP BY category
    ORDER BY total_cop DESC
""")


class QuerySpendingTool:
    name = "query_spending"
    description = "Suma los gastos del usuario (en COP) por categoría en un rango de fechas."
    args_model = QuerySpendingArgs

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def run(self, args: QuerySpendingArgs) -> QuerySpendingResult:
        rows = (
            await self._session.execute(
                _SQL,
                {"start": args.start_date, "end": args.end_date, "category": args.category},
            )
        ).mappings().all()

        totals = [CategoryTotal.model_validate(dict(r)) for r in rows]
        return QuerySpendingResult(
            start_date=args.start_date,
            end_date=args.end_date,
            totals=totals,
            grand_total_cop=sum((t.total_cop for t in totals), Decimal(0)),
        )