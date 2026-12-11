from datetime import date
from decimal import Decimal
from typing import Any, Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator

Category = Literal["comida", "transporte", "servicios", "ocio", "salud"]

class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")

# ---------- Tool 1: Postgres ----------
class QuerySpendingArgs(StrictModel):
    start_date: date = Field(description="Fecha inicial inclusive (YYYY-MM-DD)")
    end_date: date = Field(description="Fecha final inclusive (YYYY-MM-DD)")
    category: Category | None = Field(description="Categoría o null para todas")

    @model_validator(mode="after")
    def check_range(self):
        if self.end_date < self.start_date:
            raise ValueError("end_date debe ser >= start_date")
        return self

class CategoryTotal(StrictModel):
    category: Category
    count: int
    total_cop: Decimal

class QuerySpendingResult(StrictModel):
    start_date: date
    end_date: date
    totals: list[CategoryTotal]
    grand_total_cop: Decimal

# ---------- Tool 2: API externa ----------
class GetExchangeRateArgs(StrictModel):
    base: str = Field(pattern=r"^[A-Z]{3}$", description="Moneda origen ISO 4217, ej. COP")
    target: str = Field(pattern=r"^[A-Z]{3}$", description="Moneda destino ISO 4217, ej. USD")

class ErApiResponse(BaseModel):          # respuesta CRUDA del proveedor
    result: Literal["success"]           # si responde "error" → ValidationError
    base_code: str
    time_last_update_utc: str
    rates: dict[str, float]

class ExchangeRateResult(StrictModel):
    base: str
    target: str
    rate: float
    as_of: str

# ---------- Salida final del LLM (response_format) ----------
class KeyFigure(StrictModel):
    label: str
    value: float
    currency: str

class FinalAnswer(StrictModel):
    answer: str = Field(description="Respuesta en español para el usuario")
    figures: list[KeyFigure]
    tools_used: list[str]

# ---------- Contrato HTTP ----------
class ChatRequest(StrictModel):
    message: str = Field(min_length=1, max_length=2000)

class ToolTrace(BaseModel):
    name: str
    arguments: dict[str, Any]
    ok: bool
    error: str | None = None

class ChatResponse(BaseModel):
    answer: FinalAnswer
    trace: list[ToolTrace]