from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, model_validator

Category = Literal["comida", "transporte", "servicios", "ocio", "salud"]


class DomainModel(BaseModel):
    """Immutable base for domain models."""

    model_config = ConfigDict(frozen=True, extra="forbid")


class CategoryTotal(DomainModel):
    category: Category
    count: int
    total_cop: Decimal


class SpendingSummary(DomainModel):
    start_date: date
    end_date: date
    totals: list[CategoryTotal]
    grand_total_cop: Decimal

    @model_validator(mode="after")
    def _check_grand_total(self) -> "SpendingSummary":
        expected = sum((t.total_cop for t in self.totals), Decimal(0))
        if self.grand_total_cop != expected:
            raise ValueError("grand_total_cop must equal the sum of totals")
        return self


class ExchangeRate(DomainModel):
    base: str
    target: str
    rate: float
    as_of: str
