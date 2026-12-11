from datetime import date
from typing import ClassVar, Self

from pydantic import BaseModel, Field, model_validator

from app.application.contracts import StrictModel
from app.application.ports import TransactionRepository
from app.application.tools.base import Tool
from app.domain.models import Category


class QuerySpendingArgs(StrictModel):
    start_date: date = Field(description="Start of the date range, inclusive (YYYY-MM-DD).")
    end_date: date = Field(description="End of the date range, inclusive (YYYY-MM-DD).")
    # Required but nullable (no default): strict mode needs every field in `required`.
    category: Category | None = Field(
        description="Spending category to filter by, or null to include all categories."
    )

    @model_validator(mode="after")
    def _check_range(self) -> Self:
        if self.end_date < self.start_date:
            raise ValueError("end_date must be >= start_date")
        return self


class QuerySpendingTool(Tool):
    name: ClassVar[str] = "query_spending"
    description: ClassVar[str] = (
        "Sums the user's spending (in COP) by category within a date range."
    )
    args_model: ClassVar[type[BaseModel]] = QuerySpendingArgs

    def __init__(self, repository: TransactionRepository) -> None:
        self._repository = repository

    async def run(self, args: BaseModel) -> BaseModel:
        assert isinstance(args, QuerySpendingArgs)
        return await self._repository.summarize_spending(
            args.start_date, args.end_date, args.category
        )
