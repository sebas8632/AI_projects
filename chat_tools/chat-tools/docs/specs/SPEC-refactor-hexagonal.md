# SPEC: Refactor de `chat-tools` a arquitectura hexagonal (Ports & Adapters)

> Documento de Spec-Driven Development. Está escrito para que un agente ejecutor (por ejemplo Claude Code) lo lea completo y lo ejecute paso a paso sobre el repositorio `chat-tools`. La fuente de verdad es este documento: si algo no está aquí, no se inventa; se pregunta o se anota como supuesto en el reporte final.

---

## 0. Instrucciones para el agente ejecutor

1. Lee este spec completo antes de tocar código.
2. Ejecuta los pasos de la sección 9 **en orden**. No avances si el checkpoint del paso no pasa.
3. Después de cada paso corre: `uv run pytest -q`, `uv run ruff check .` y `uv run mypy app tests` (instalar ruff y mypy en el paso 1). Si algo falla, corrígelo antes de seguir.
4. Si el directorio es un repo git, haz un commit por paso con mensaje convencional (`refactor: ...`, `test: ...`, `docs: ...`). Nunca commitees `.env`.
5. No cambies el contrato HTTP público (sección 3). No cambies el seed ni los datos de ejemplo.
6. Código, comentarios, nombres de tests y mensajes de log en **inglés**. La documentación (`docs/`) en **español**.
7. No agregues dependencias fuera de las listadas en la sección 8.
8. Al terminar, entrega el reporte final descrito en la sección 12.

---

## 1. Contexto

`chat-tools` es una API FastAPI con un endpoint `POST /chat/tools`. Recibe una pregunta en lenguaje natural, se la pasa a un LLM (OpenAI, Chat Completions) y el LLM puede llamar a dos tools:

- `query_spending`: consulta la tabla `transactions` en Postgres (suma gastos en COP por categoría y rango de fechas).
- `get_exchange_rate`: consulta la API pública `https://open.er-api.com/v6` (tasa de cambio entre dos monedas).

La respuesta final del LLM se fuerza a un modelo Pydantic (`FinalAnswer`) usando `response_format`. Los argumentos de las tools usan schemas estrictos (`strict: true`) y se vuelven a validar con Pydantic.

### Estado actual (a refactorizar)

```
app/
├── main.py            # lifespan + endpoint
├── config.py          # Settings (instancia global al importar)
├── db.py              # engine + get_session
├── schemas.py         # TODOS los modelos juntos
├── dependencies.py    # get_llm, get_registry
├── tools/
│   ├── __init__.py    # reexporta Tool, ToolRegistry
│   ├── base.py        # Protocol Tool
│   ├── registry.py    # ToolRegistry (usa openai directamente)
│   ├── transactions.py# QuerySpendingTool (SQL + SQLAlchemy dentro de la tool)
│   └── fx.py          # ExchangeRateTool (httpx dentro de la tool)
└── services/
    └── agent.py       # loop del agente, acoplado a AsyncOpenAI
tests/
├── test_registry.py
└── test_tools.py
```

### Problemas que el refactor debe resolver

| # | Problema | Consecuencia |
|---|----------|--------------|
| P1 | `schemas.py` mezcla contratos HTTP, de tools, de dominio y del LLM | difícil saber qué cambia con qué |
| P2 | Las tools importan `sqlalchemy` y `httpx` directamente | no se prueban sin DB ni red |
| P3 | `agent.py` depende de `AsyncOpenAI` | no se puede probar el loop sin llamar a OpenAI ni cambiar de proveedor |
| P4 | `settings = Settings()` se ejecuta al importar | los tests fallan si no existe `.env` |
| P5 | `app = FastAPI(...)` a nivel de módulo | no se puede crear una app de prueba con otra configuración |
| P6 | Errores del agente son un único `AgentError` genérico | no se distinguen rechazo del modelo, salida inválida o límite de iteraciones |
| P7 | No hay verificación automática de la regla de dependencias | la arquitectura se degrada con el tiempo |

---

## 2. Decisión de arquitectura (ADR)

**Decisión:** arquitectura hexagonal (Ports & Adapters) con cuatro capas: `domain`, `application`, `infrastructure`, `api` (más `core` para configuración transversal).

**Por qué hexagonal y no otra:**

| Opción | Veredicto |
|--------|-----------|
| Capas planas (estado actual) | Funciona, pero las dependencias externas se filtran a la lógica (P2, P3) |
| Clean Architecture completa (use cases, interactors, presenters, DTOs por capa) | Demasiado ceremonial para 2 tools y 1 endpoint |
| Vertical slices (una carpeta por feature) | Buen encaje cuando hay muchas features; aquí hay una sola |
| **Hexagonal ligera** | Aísla justo lo que cambia: el LLM, la DB y las APIs externas. Hace testeable el agente con un LLM falso |

**Las tres decisiones clave:**

1. **El LLM es un puerto** (`LLMClient`). El agente orquesta; el adaptador de OpenAI traduce. Cambiar de proveedor o de API (Chat Completions → Responses, o un modelo local) toca un solo archivo.
2. **Las tools dependen de puertos, no de librerías.** `QuerySpendingTool` recibe un `TransactionRepository`; `ExchangeRateTool` recibe un `ExchangeRateProvider`. SQL y HTTP viven en `infrastructure`. Cada adaptador (y cada fake de pruebas) **hereda explícitamente** del puerto que implementa, para que la relación sea visible en el código y un type checker pueda validar las firmas.
3. **Un único composition root** (`api/dependencies.py`) decide qué implementación concreta se usa. Los tests lo sobrescriben con fakes.

---

## 3. Contrato público (NO debe cambiar)

### `POST /chat/tools`

Request:
```json
{ "message": "string, 1..2000 caracteres" }
```
(`extra="forbid"`: campos desconocidos → 422.)

Response 200:
```json
{
  "answer": {
    "answer": "string",
    "figures": [{ "label": "string", "value": 0.0, "currency": "string" }],
    "tools_used": ["string"]
  },
  "trace": [
    { "name": "string", "arguments": {}, "ok": true, "error": null }
  ]
}
```

Errores:
- 422: validación del request (comportamiento por defecto de FastAPI).
- 502 con `{"detail": "<mensaje>"}`: cualquier fallo del agente (rechazo del modelo, salida inválida, límite de iteraciones, error del proveedor LLM).

### Nuevo (aditivo)

- `GET /health` → `200 {"status": "ok"}`. Solo liveness; no toca DB ni red.

### Ejecución

`uv run uvicorn app.main:create_app --factory --reload` (el entrypoint pasa a ser una fábrica; ver 6.10).

---

## 4. Arquitectura objetivo

### 4.1 Estructura de carpetas

```
chat-tools/
├── app/
│   ├── __init__.py
│   ├── main.py                          # create_app() + lifespan
│   ├── core/
│   │   ├── __init__.py
│   │   ├── config.py                    # Settings + get_settings()
│   │   └── logging.py                   # configure_logging()
│   ├── domain/
│   │   ├── __init__.py
│   │   ├── models.py                    # Category, CategoryTotal, SpendingSummary, ExchangeRate
│   │   └── errors.py                    # excepciones de dominio y de agente
│   ├── application/
│   │   ├── __init__.py
│   │   ├── contracts.py                 # Message, ToolCall, ToolDefinition, LLMTurn, FinalAnswer, KeyFigure, ToolTrace
│   │   ├── ports.py                     # TransactionRepository, ExchangeRateProvider, LLMClient
│   │   ├── prompts.py                   # SYSTEM_PROMPT + build_system_prompt()
│   │   ├── agent.py                     # AgentService (el loop)
│   │   └── tools/
│   │       ├── __init__.py              # reexporta Tool, ToolRegistry
│   │       ├── base.py                  # Protocol Tool
│   │       ├── registry.py              # ToolRegistry
│   │       ├── spending.py              # QuerySpendingArgs + QuerySpendingTool
│   │       └── exchange_rate.py         # GetExchangeRateArgs + ExchangeRateTool
│   ├── infrastructure/
│   │   ├── __init__.py
│   │   ├── db/
│   │   │   ├── __init__.py
│   │   │   ├── session.py               # create_engine, create_session_factory
│   │   │   └── transaction_repository.py# SqlAlchemyTransactionRepository
│   │   ├── fx/
│   │   │   ├── __init__.py
│   │   │   └── er_api_provider.py       # ErApiExchangeRateProvider + ErApiResponse (DTO externo)
│   │   └── llm/
│   │       ├── __init__.py
│   │       └── openai_client.py         # OpenAIChatClient
│   └── api/
│       ├── __init__.py
│       ├── schemas.py                   # ChatRequest, ChatResponse
│       ├── dependencies.py              # composition root
│       ├── error_handlers.py            # AgentError → 502
│       └── routes/
│           ├── __init__.py
│           ├── chat.py                  # POST /chat/tools
│           └── health.py                # GET /health
├── tests/
│   ├── conftest.py
│   ├── fakes.py                         # FakeLLMClient, FakeTransactionRepository, FakeExchangeRateProvider
│   ├── unit/
│   │   ├── test_domain_models.py
│   │   ├── test_tool_args.py
│   │   ├── test_spending_tool.py
│   │   ├── test_exchange_rate_tool.py
│   │   ├── test_registry.py
│   │   ├── test_agent_service.py
│   │   └── test_openai_client_mapping.py
│   ├── integration/
│   │   ├── test_transaction_repository.py   # requiere Postgres (marker: integration)
│   │   └── test_er_api_provider.py          # httpx mockeado con respx
│   ├── api/
│   │   └── test_chat_endpoint.py
│   └── architecture/
│       └── test_dependency_rule.py
├── scripts/seed.sql                     # SIN CAMBIOS
├── docs/                                # lo genera el paso 10
├── compose.yaml                         # ver 6.11
├── Makefile
├── .env.example
├── .gitignore                           # debe incluir .env
└── pyproject.toml
```

### 4.2 Regla de dependencias (obligatoria y verificada por test)

| Capa | Puede importar de |
|------|-------------------|
| `domain` | solo stdlib y `pydantic` |
| `application` | `domain`, stdlib, `pydantic` (NO `core`, NO `infrastructure`, NO `api`, NO `openai`, `sqlalchemy`, `httpx`, `fastapi`) |
| `infrastructure` | `domain`, `application.ports`, `application.contracts`, `application.tools.base` si hiciera falta, `core`, y las librerías externas |
| `api` | todas las capas (aquí vive el composition root) |
| `core` | nada interno |

Flujo de dependencias: `api → application → domain` y `infrastructure → application(ports/contracts) → domain`. Nunca al revés.

---

## 5. Contratos de interfaces

### 5.1 Dominio (`app/domain/models.py`)

Modelos Pydantic **inmutables** (`ConfigDict(frozen=True, extra="forbid")`):

```python
Category = Literal["comida", "transporte", "servicios", "ocio", "salud"]

class CategoryTotal(BaseModel):  category: Category; count: int; total_cop: Decimal
class SpendingSummary(BaseModel): start_date: date; end_date: date; totals: list[CategoryTotal]; grand_total_cop: Decimal
class ExchangeRate(BaseModel):    base: str; target: str; rate: float; as_of: str
```

Regla: `SpendingSummary.grand_total_cop` debe ser la suma de `totals[*].total_cop` (validador `model_validator(mode="after")`).

### 5.2 Errores (`app/domain/errors.py`)

```python
class DomainError(Exception): ...
class ExchangeRateUnavailableError(DomainError): ...   # proveedor falló o moneda no soportada
class SpendingQueryError(DomainError): ...              # fallo al consultar gastos

class AgentError(Exception): ...                        # base de errores del agente
class LLMRefusalError(AgentError): ...                  # el modelo rechazó la solicitud
class InvalidLLMOutputError(AgentError): ...            # sin tool calls y sin respuesta parseada
class MaxIterationsExceededError(AgentError): ...       # superó max_tool_iterations
class LLMProviderError(AgentError): ...                 # fallo de red/API del proveedor LLM
```

Mensajes (se exponen en `detail` del 502; ver 5.5):
- `LLMRefusalError`: `"The model refused the request: {refusal}"`
- `InvalidLLMOutputError`: `"The model did not return a valid final answer"`
- `MaxIterationsExceededError`: `"Maximum tool iterations exceeded"`
- `LLMProviderError`: `"The LLM provider failed"` (no incluir detalles internos ni la API key)

### 5.3 Contratos de la capa de aplicación (`app/application/contracts.py`)

```python
class StrictModel(BaseModel): model_config = ConfigDict(extra="forbid")

class ToolCall(StrictModel):       id: str; name: str; arguments: str     # arguments = JSON crudo del LLM
class Message(StrictModel):
    role: Literal["system", "user", "assistant", "tool"]
    content: str | None = None
    tool_calls: list[ToolCall] | None = None
    tool_call_id: str | None = None

@dataclass(frozen=True)
class ToolDefinition:              name: str; description: str; args_model: type[BaseModel]

class KeyFigure(StrictModel):      label: str; value: float; currency: str
class FinalAnswer(StrictModel):    answer: str (description: "Answer for the user, in Spanish"); figures: list[KeyFigure]; tools_used: list[str]
class ToolTrace(BaseModel):        name: str; arguments: dict[str, Any]; ok: bool; error: str | None = None

@dataclass(frozen=True)
class LLMTurn:
    tool_calls: list[ToolCall]     # vacío si es respuesta final
    final: FinalAnswer | None      # presente solo si no hay tool_calls
    refusal: str | None = None
    content: str | None = None     # texto del assistant, para reinyectar al historial
```

### 5.4 Puertos (`app/application/ports.py`), todos `typing.Protocol`

```python
class TransactionRepository(Protocol):
    async def summarize_spending(
        self, start_date: date, end_date: date, category: Category | None
    ) -> SpendingSummary: ...

class ExchangeRateProvider(Protocol):
    async def get_rate(self, base: str, target: str) -> ExchangeRate: ...

class LLMClient(Protocol):
    async def complete(
        self, messages: Sequence[Message], tools: Sequence[ToolDefinition]
    ) -> LLMTurn: ...
```

**Convención de implementación:** los puertos son `Protocol`, pero toda clase concreta que los implemente (adaptadores de `infrastructure` y fakes de `tests/fakes.py`) declara la herencia: `class SqlAlchemyTransactionRepository(TransactionRepository)`. Python no valida firmas en runtime; la herencia explícita documenta el contrato y `mypy` (ver 6.11) valida las firmas: si un adaptador o fake no coincide con su puerto, `make typecheck` falla.

El puerto `LLMClient` fija internamente `response_format=FinalAnswer` y `parallel_tool_calls=False`; son detalles del adaptador, no del agente.

### 5.5 Mapeo errores → HTTP (`app/api/error_handlers.py`)

Un `exception_handler(AgentError)` devuelve `JSONResponse(status_code=502, content={"detail": str(exc)})`. Las rutas **no** hacen `try/except`.

---

## 6. Especificación archivo por archivo

### 6.1 `app/core/config.py`
- `Settings(BaseSettings)` con `model_config = SettingsConfigDict(env_file=".env", extra="ignore")`.
- Campos: `database_url: str`, `openai_api_key: SecretStr`, `llm_model: str`, `fx_base_url: str = "https://open.er-api.com/v6"`, `fx_timeout_seconds: float = 10.0`, `max_tool_iterations: int = Field(5, ge=1, le=20)`, `log_level: str = "INFO"`.
- `@lru_cache def get_settings() -> Settings`. **Prohibido** instanciar `Settings()` a nivel de módulo (P4).
- El valor de la API key solo se lee con `.get_secret_value()` en el adaptador de OpenAI.

### 6.2 `app/core/logging.py`
- `configure_logging(level: str) -> None` con `logging.basicConfig` y formato `%(asctime)s %(levelname)s %(name)s %(message)s`.
- Cada módulo usa `logger = logging.getLogger(__name__)`. Prohibido `print`.

### 6.3 `app/domain/*`
Implementar exactamente 5.1 y 5.2. Sin imports de otras capas.

### 6.4 `app/application/tools/`

**`base.py`**
```python
class Tool(Protocol):
    name: ClassVar[str]
    description: ClassVar[str]
    args_model: ClassVar[type[BaseModel]]
    async def run(self, args: BaseModel) -> BaseModel: ...
```

**`spending.py`**
- `QuerySpendingArgs(StrictModel)`: `start_date: date`, `end_date: date`, `category: Category | None` (**sin default**, obligatorio pero nullable: requisito del modo strict). Validador: `end_date >= start_date`, si no `ValueError("end_date must be >= start_date")`. Cada `Field` con `description` clara para el LLM.
- `QuerySpendingTool(repository: TransactionRepository)`: `name="query_spending"`, `description="Sums the user's spending (in COP) by category within a date range."`. `run` delega en `repository.summarize_spending(...)` y devuelve `SpendingSummary`.

**`exchange_rate.py`**
- `GetExchangeRateArgs(StrictModel)`: `base` y `target` con `pattern=r"^[A-Z]{3}$"`.
- `ExchangeRateTool(provider: ExchangeRateProvider)`: `name="get_exchange_rate"`, `description="Gets the current exchange rate between two ISO 4217 currencies."`. `run` delega en `provider.get_rate(...)` y devuelve `ExchangeRate`.

**`registry.py`**
- `ToolRegistry(tools: Iterable[Tool])`: rechaza nombres duplicados con `ValueError("Duplicate tool: {name}")`.
- `get(name) -> Tool | None`.
- `definitions() -> list[ToolDefinition]` (reemplaza `openai_schemas`; no importa `openai`).

**`__init__.py`**: solo reexporta `Tool` y `ToolRegistry`.

### 6.5 `app/application/prompts.py`
- `build_system_prompt(today: date) -> str`. Contenido en inglés, con estas reglas explícitas: (a) hoy es `{today}`; (b) los montos de la DB están en COP; (c) usar `query_spending` para gastos y `get_exchange_rate` para conversiones; (d) nunca inventar cifras, toda cifra debe venir de una tool; (e) **responder siempre en español**.
- Fuera del loop para poder versionarlo y probarlo.

### 6.6 `app/application/agent.py`

`AgentService(llm: LLMClient, registry: ToolRegistry, max_iterations: int, clock: Callable[[], date] = date.today)`.

`async def run(self, message: str) -> tuple[FinalAnswer, list[ToolTrace]]`:

1. Historial inicial: mensaje `system` (`build_system_prompt(self._clock())`) + mensaje `user`.
2. Repetir hasta `max_iterations`:
   1. `turn = await llm.complete(messages, registry.definitions())`.
   2. `turn.refusal` → `raise LLMRefusalError`.
   3. Sin `tool_calls`: si `turn.final is None` → `raise InvalidLLMOutputError`; si no, devolver `(turn.final, trace)`.
   4. Con `tool_calls`: agregar mensaje `assistant` con `content` y `tool_calls`; ejecutar **cada** tool call con `_execute_tool`; agregar un mensaje `tool` por resultado.
3. Agotado el límite → `raise MaxIterationsExceededError`.

`_execute_tool(name, raw_args) -> tuple[str, ToolTrace]` (conserva el comportamiento actual):
- Tool desconocida → contenido `{"error": "unknown tool: <name>"}`, trace `ok=False, error="unknown tool"`.
- `args = tool.args_model.model_validate_json(raw_args)` (capa de validación 2). Si lanza `ValidationError` → contenido `{"error": "invalid arguments", "details": e.errors(include_url=False)}` (serializado con `default=str`) para que el LLM se corrija; trace `ok=False`.
- `result = await tool.run(args)`; contenido = `result.model_dump_json()`; trace `ok=True, arguments=args.model_dump(mode="json")`.
- Cualquier otra `Exception` → contenido `{"error": str(e)}`; trace `ok=False`. **No** se propaga: el LLM decide cómo explicarlo.
- `raw_args` que no es JSON → trace con `arguments={"_raw": raw_args}`.
- Logging por tool call a nivel `INFO`: `name`, `ok`, `duration_ms`. Argumentos y resultados solo a nivel `DEBUG`. Nunca loggear secretos.

El agente **no** importa `openai`, `sqlalchemy`, `httpx`, `fastapi` ni `core`.

### 6.7 `app/infrastructure/db/`

**`session.py`**
- `create_engine(database_url: str) -> AsyncEngine` (`pool_pre_ping=True`).
- `create_session_factory(engine) -> async_sessionmaker[AsyncSession]` (`expire_on_commit=False`).

**`transaction_repository.py`** — `SqlAlchemyTransactionRepository(TransactionRepository)`, constructor `(session: AsyncSession)`:
- SQL como constante de módulo, **parametrizada** (nunca f-strings):
  ```sql
  SELECT category, COUNT(*) AS count, COALESCE(SUM(amount_cop), 0) AS total_cop
  FROM transactions
  WHERE occurred_on BETWEEN :start AND :end
    AND (CAST(:category AS text) IS NULL OR category = CAST(:category AS text))
  GROUP BY category
  ORDER BY total_cop DESC
  ```
  (El doble `CAST` es necesario: asyncpg no infiere el tipo de un parámetro `NULL`.)
- Mapea filas a `CategoryTotal` y devuelve `SpendingSummary`, con `grand_total_cop` calculado con `Decimal`.
- Errores de SQLAlchemy se envuelven en `SpendingQueryError` (con `raise ... from exc`).

### 6.8 `app/infrastructure/fx/er_api_provider.py`
- `ErApiResponse(BaseModel)` (DTO externo, **no** es un modelo de dominio): `result: Literal["success"]`, `base_code: str`, `time_last_update_utc: str`, `rates: dict[str, float]`.
- `ErApiExchangeRateProvider(ExchangeRateProvider)`, constructor `(http: httpx.AsyncClient)`:
  - `GET /latest/{base}`, `raise_for_status()`, valida con `ErApiResponse`.
  - Moneda destino ausente → `ExchangeRateUnavailableError(f"Currency {target} is not supported")`.
  - `httpx.HTTPError` y `ValidationError` se envuelven en `ExchangeRateUnavailableError`.
  - Devuelve `ExchangeRate` de dominio.

### 6.9 `app/infrastructure/llm/openai_client.py`
`OpenAIChatClient(LLMClient)`, constructor `(client: AsyncOpenAI, model: str)`:
- Convierte `Message` → dicts de OpenAI (incluyendo `tool_calls` y `tool_call_id`).
- Convierte `ToolDefinition` → `openai.pydantic_function_tool(def.args_model, name=def.name, description=def.description)`.
- Llama `client.chat.completions.parse(model=..., messages=..., tools=..., response_format=FinalAnswer, parallel_tool_calls=False)`. Si `tools` está vacío, **omitir** `tools` y `parallel_tool_calls` (la API los rechaza vacíos).
- Convierte la respuesta a `LLMTurn` (`tool_calls`, `final=message.parsed`, `refusal`, `content`).
- Errores `openai.OpenAIError` → `LLMProviderError` con `raise ... from exc`.
- Funciones de mapeo como funciones puras de módulo (`to_openai_messages`, `to_openai_tools`, `to_llm_turn`) para poder probarlas sin red.

### 6.10 `app/api/` y `app/main.py`

**`api/schemas.py`**: `ChatRequest(StrictModel)` (`message: str = Field(min_length=1, max_length=2000)`) y `ChatResponse(BaseModel)` (`answer: FinalAnswer`, `trace: list[ToolTrace]`).

**`api/dependencies.py`** (composition root; único lugar que conoce las implementaciones concretas). Usar `Annotated[..., Depends(...)]`. Proveedores:
- `get_app_settings()` → `get_settings()`.
- `get_http_client(request)` / `get_llm_client(request)` → leen de `request.app.state`.
- `get_session(request)` → abre una sesión desde `request.app.state.session_factory` y la cierra al terminar (generador async).
- `get_transaction_repository`, `get_exchange_rate_provider`, `get_tool_registry` (arma `QuerySpendingTool` y `ExchangeRateTool`), `get_agent_service` (inyecta `max_iterations` desde settings).

**`api/routes/chat.py`**: `POST /chat/tools`, `response_model=ChatResponse`, recibe `AgentService` por `Depends`, devuelve `ChatResponse`. Sin `try/except`.

**`api/routes/health.py`**: `GET /health`.

**`api/error_handlers.py`**: `register_error_handlers(app)` según 5.5.

**`main.py`**:
- `create_app(settings: Settings | None = None) -> FastAPI`. Registra routers y handlers.
- `lifespan`: crea `engine`, `session_factory`, `httpx.AsyncClient(base_url=fx_base_url, timeout=fx_timeout_seconds)`, `AsyncOpenAI(api_key=...)`, `OpenAIChatClient`; los guarda en `app.state`; al cerrar libera todo (`aclose`, `close`, `engine.dispose`).
- Llama a `configure_logging` al arrancar.
- **No** debe existir `app = create_app()` a nivel de módulo (P5).

### 6.11 Herramientas del proyecto

**`compose.yaml`**: servicio `db` con `postgres:16`, variables `POSTGRES_USER=app`, `POSTGRES_PASSWORD=app`, `POSTGRES_DB=chat_tools`, puerto `"5433:5432"`, y **sin** montar `scripts/seed.sql` (el seed se carga por stdin; ver Makefile). Motivo: un Postgres local suele ocupar el 5432 y el montaje de archivos sueltos falla en algunos entornos con VM (Colima).

**`Makefile`** (targets): `db-up` (`docker compose up -d` + esperar con `pg_isready`), `db-down` (`docker compose down -v`), `seed` (`docker compose exec -T db psql -U app -d chat_tools < scripts/seed.sql`), `db-reset` (`db-down db-up seed`), `run` (`uv run uvicorn app.main:create_app --factory --reload`), `test` (`uv run pytest -q -m "not integration"`), `test-all` (`uv run pytest -q`), `lint` (`uv run ruff check .`), `fmt` (`uv run ruff format .`), `typecheck` (`uv run mypy app tests`).

**`.env.example`**:
```
DATABASE_URL=postgresql+asyncpg://app:app@localhost:5433/chat_tools
OPENAI_API_KEY=sk-replace-me
LLM_MODEL=replace-with-a-model-that-supports-tools-and-structured-outputs
FX_BASE_URL=https://open.er-api.com/v6
FX_TIMEOUT_SECONDS=10
MAX_TOOL_ITERATIONS=5
LOG_LEVEL=INFO
```

**`pyproject.toml`** (sección pytest):
```toml
[tool.pytest.ini_options]
asyncio_mode = "auto"
asyncio_default_fixture_loop_scope = "function"
testpaths = ["tests"]
pythonpath = ["."]
markers = ["integration: needs a running Postgres (make db-up seed)"]
```
Más `[tool.ruff]` con `line-length = 100` y reglas `E,F,I,UP,B`, y `[tool.mypy]` con `plugins = ["pydantic.mypy"]`, `python_version = "3.12"` y `warn_unused_ignores = true`.

---

## 7. Estrategia de pruebas

Pirámide: muchos unit tests rápidos sin red ni DB, pocos de integración, uno de arquitectura.

**`tests/fakes.py`**
- Cada fake hereda explícitamente de su puerto (ver 5.4).
- `FakeLLMClient(turns: list[LLMTurn])`: devuelve los turnos en orden y guarda las llamadas recibidas (`self.calls`) para aserciones.
- `FakeTransactionRepository(summary | exception)` y `FakeExchangeRateProvider(rate | exception)`.

**Casos mínimos obligatorios**

| Archivo | Casos |
|---------|-------|
| `test_domain_models` | suma incoherente en `SpendingSummary` falla; modelos son inmutables |
| `test_tool_args` | rechaza moneda inválida (`"pesos"`); rechaza rango invertido; acepta `category=None`; rechaza campos extra; el schema generado por `openai.pydantic_function_tool` tiene `strict: true`, `additionalProperties: false` y todos los campos en `required` |
| `test_spending_tool` | delega en el repositorio con los args correctos; propaga el resultado |
| `test_exchange_rate_tool` | delega en el provider; propaga excepciones de dominio |
| `test_registry` | schema/definición generados; duplicados → `ValueError`; `get` devuelve `None` si no existe |
| `test_agent_service` | (1) respuesta directa sin tools; (2) una tool y luego respuesta; (3) dos tools encadenadas y `tools_used`/`trace` correctos; (4) tool desconocida → trace `ok=False` y el loop continúa; (5) argumentos inválidos → el error vuelve al LLM y trace `ok=False`; (6) excepción de tool → no se propaga; (7) `refusal` → `LLMRefusalError`; (8) sin tool calls y `final=None` → `InvalidLLMOutputError`; (9) límite de iteraciones → `MaxIterationsExceededError`; (10) el system prompt incluye la fecha del reloj inyectado y la instrucción de responder en español; (11) el historial enviado al LLM contiene los mensajes `tool` con el `tool_call_id` correcto |
| `test_openai_client_mapping` | `Message`→dict de OpenAI (con tool_calls y tool); `ToolDefinition`→function tool strict; `LLMTurn` desde una respuesta simulada con tool calls, con `parsed` y con `refusal`; sin tools → no se envían `tools` ni `parallel_tool_calls` |
| `test_transaction_repository` (`@pytest.mark.integration`) | contra el Postgres del compose: total de comida en noviembre = 281000; `category=None` agrupa todas; rango vacío → totales vacíos y `grand_total_cop == 0` |
| `test_er_api_provider` | respuesta válida; `result: "error"` → `ExchangeRateUnavailableError`; moneda ausente; error HTTP 500; timeout |
| `test_chat_endpoint` | con `dependency_overrides[get_agent_service]`: 200 con el contrato exacto; 422 con mensaje vacío, demasiado largo o campo extra; 502 con `detail` correcto para cada `AgentError`; `GET /health` |
| `test_dependency_rule` | recorre `app/**/*.py` con `ast` y falla si se viola la tabla de 4.2 (mensaje con archivo e import ofensivo) |

Los tests de API usan `httpx.ASGITransport` (o `TestClient`) con `create_app(Settings(...))` construido con valores falsos, sin tocar `.env`.

---

## 8. Dependencias

Ya instaladas: `fastapi`, `uvicorn[standard]`, `openai`, `sqlalchemy[asyncio]`, `asyncpg`, `httpx`, `pydantic-settings`, `pytest`, `pytest-asyncio`, `respx`.
Añadir (dev): `ruff` y `mypy`. Ninguna otra.

---

## 9. Plan de ejecución (pasos y checkpoints)

| Paso | Trabajo | Checkpoint |
|------|---------|------------|
| 0 | Crear rama `refactor/hexagonal`. Correr `uv run pytest -q` y anotar el resultado base. No modificar nada más | baseline documentado |
| 1 | `core/` (config con `get_settings`, logging), `.env.example`, `.gitignore`, ajustes de `pyproject.toml`, instalar `ruff` | `pytest` y `ruff` pasan |
| 2 | `domain/models.py` y `domain/errors.py` + `test_domain_models` | tests del paso pasan |
| 3 | `application/contracts.py` y `application/ports.py`, `tests/fakes.py` | importan sin errores |
| 4 | `infrastructure/` (db, fx, llm) + `test_er_api_provider`, `test_openai_client_mapping`, `test_transaction_repository` | unit e integration pasan (levantar DB con `make db-reset`) |
| 5 | `application/tools/` (base, spending, exchange_rate, registry, `__init__`) + `test_tool_args`, `test_spending_tool`, `test_exchange_rate_tool`, `test_registry` | pasan |
| 6 | `application/prompts.py`, `application/agent.py` + `test_agent_service` (los 11 casos) | pasan |
| 7 | `api/` + `main.py` (fábrica) + `test_chat_endpoint`. Después **eliminar** los archivos antiguos: `app/schemas.py`, `app/db.py`, `app/config.py`, `app/dependencies.py`, `app/services/`, `app/tools/` (la carpeta vieja) y los tests viejos | pasan; `grep -r "from app.schemas\|from app.db\|from app.services" app tests` no devuelve nada |
| 8 | `compose.yaml` (puerto 5433, sin montaje del seed), `Makefile` | `make db-reset` deja `SELECT COUNT(*) FROM transactions` en `6` |
| 9 | `test_dependency_rule`. Humo manual real: `make run` y el `curl` de la sección 11 | arquitectura verificada y respuesta equivalente a la de referencia |
| 10 | Documentación (sección 10): `docs/ARCHITECTURE.md` y `docs/ARCHITECTURE_DIAGRAM.md` | criterios de la sección 10 cumplidos |

---

## 10. Entregables de documentación (se generan al terminar el paso 9)

**Regla general:** la documentación se escribe **leyendo el código ya generado**, archivo por archivo, no copiando este spec. Si el código y el spec difieren, gana el código y se anota la diferencia en el reporte final.

### 10.1 `docs/ARCHITECTURE.md` (español, para alguien que no domina Python ni SQL)

Tono didáctico, sin asumir conocimientos previos. Cada término técnico se explica la primera vez que aparece o se enlaza al glosario. Estructura obligatoria:

1. **Qué hace el proyecto**, en lenguaje cotidiano, con un ejemplo de pregunta y respuesta reales.
2. **Idea general con una analogía** (por ejemplo, un restaurante: el mesero es la API, la cocina es la capa de aplicación, los proveedores son la infraestructura, el LLM es un asesor al que se le consulta). Una tabla que mapee cada pieza de la analogía con carpetas del proyecto.
3. **Vista de capas** y la **regla de dependencias** explicada con un ejemplo de qué está permitido y qué no, y por qué ayuda.
4. **Recorrido de una petición paso a paso**, desde el `curl` hasta la respuesta, citando el archivo y la función que actúa en cada paso.
5. **Archivo por archivo.** Para **cada** archivo de `app/`, `tests/`, `scripts/`, además de `compose.yaml`, `Makefile`, `.env.example` y `pyproject.toml`, una ficha con:
   - **Para qué existe** (una frase).
   - **Qué contiene** (clases, funciones, constantes principales, con su explicación).
   - **Cómo funciona** (explicación de las partes no obvias, línea a línea cuando haga falta).
   - **Conceptos que necesitas saber** (enlaces al glosario).
   - **Qué se rompería si lo borras o lo cambias.**
   - **Ejemplo breve** cuando ayude (entrada → salida).
6. **SQL explicado desde cero:** `CREATE TABLE`, tipos de dato, `CHECK`, `INSERT`, y la consulta del repositorio línea por línea (`SELECT`, `WHERE`, `BETWEEN`, `COUNT`, `SUM`, `COALESCE`, `CAST`, `GROUP BY`, `ORDER BY`), qué es un parámetro enlazado (`:start`) y por qué **nunca** se arma SQL pegando texto (inyección SQL), con un ejemplo de lo que pasaría.
7. **AI Engineering en este proyecto:** qué es *tool calling*; qué son *structured outputs* y `strict`; por qué el LLM **no** escribe SQL; las 4 capas de validación y qué atrapa cada una; el loop del agente y su límite de iteraciones; qué pasa cuando una tool falla; por qué el LLM es un puerto (cambiar de proveedor); cómo se prueba un agente sin llamar al LLM real (el `FakeLLMClient`); qué son los *evals* y cómo se conectarían a este diseño.
8. **Cómo agregar una tool nueva**, tutorial con un ejemplo completo y pequeño (archivos a crear/editar, en orden).
9. **Cómo ejecutar y probar** (comandos del Makefile y qué significa cada salida).
10. **Problemas comunes y su solución**, incluyendo al menos: puerto 5432 ocupado por otro Postgres (`role "app" does not exist`), `seed.sql` convertido en carpeta por Docker, `no tests ran` por nombres de archivo, `ModuleNotFoundError: No module named 'app'`, `uvicorn` sin `--factory`, API key mal configurada, modelo inexistente.
11. **Glosario**: async/await, Pydantic, Protocol, inyección de dependencias, composition root, adaptador/puerto, ORM vs SQL, endpoint, JSON, variable de entorno, mock/fake, test unitario vs de integración, token, tool calling, structured output, schema, idempotencia (si se usa).

Criterios de aceptación: no queda ningún archivo `.py`/`.sql`/de config del proyecto sin su ficha; ninguna ficha tiene menos de las 5 secciones; todo comando incluido se probó o se marca como "no verificado".

### 10.2 `docs/ARCHITECTURE_DIAGRAM.md` (diagramas Mermaid)

Un solo archivo con bloques ```` ```mermaid ````, cada uno con título y 2-3 líneas que expliquen cómo leerlo. Diagramas obligatorios:

1. **Arquitectura completa por capas** (`flowchart`): cliente, capa `api`, `application` (agente, registry, tools, puertos), `domain`, `infrastructure` (adaptadores) y **sistemas externos** (OpenAI, Postgres, open.er-api.com). Flechas de dependencia hacia adentro y flechas de ejecución en runtime. Incluir el composition root.
2. **Secuencia de una petición** (`sequenceDiagram`) para la pregunta de ejemplo: cliente → ruta → `AgentService` → `LLMClient` → OpenAI → tool `query_spending` → repositorio → Postgres → LLM de nuevo → tool `get_exchange_rate` → proveedor → API externa → LLM → respuesta final validada.
3. **Loop del agente y validaciones** (`flowchart`): inicio, llamada al LLM, decisiones (¿rechazo?, ¿hay tool calls?, ¿tool conocida?, ¿argumentos válidos?, ¿ejecución ok?, ¿límite alcanzado?), caminos de error y a qué excepción/HTTP lleva cada uno.
4. **Capas de validación de datos** (`flowchart` lineal): request HTTP (`ChatRequest`) → argumentos del LLM (schema strict + `model_validate_json`) → respuesta de la API externa (`ErApiResponse`) → salida final (`response_format=FinalAnswer`) → respuesta HTTP (`ChatResponse`).
5. **Vista de AI Engineering** (`flowchart`): *Prompt* (system prompt) → *Tool schemas generados desde Pydantic* → *LLM* → *Structured output* → *Guardrails* (strict, límite de iteraciones, SQL parametrizado, sin SQL generado por el LLM, rechazo) → *Observabilidad* (logs con duración por tool, `trace` en la respuesta). Añadir con línea punteada y etiqueta "futuro" los componentes **no implementados**: persistencia de trazas (`agent_runs`), set de evals, usuario de DB de solo lectura, migración a Responses API.
6. **Regla de dependencias** (`flowchart` pequeño) que muestre qué capa puede importar de cuál.

Criterios de aceptación: los 6 diagramas existen; usan solo nombres que existen en el código; sintaxis válida. Validar con `npx -y @mermaid-js/mermaid-cli -i docs/ARCHITECTURE_DIAGRAM.md` si hay red/Node disponible; si no, mantener sintaxis simple (etiquetas entre comillas cuando tengan paréntesis o caracteres especiales) y marcar "no validado con mmdc" en el reporte.

---

## 11. Criterios de aceptación globales (Definition of Done)

1. `make test` y `make test-all` pasan (el segundo con la DB levantada y el seed cargado).
2. `make lint` y `make typecheck` sin errores.
3. `test_dependency_rule` pasa y falla si se introduce a propósito `import sqlalchemy` en `app/application/`. (Comprobarlo una vez y revertir.)
4. Con `make db-reset` y `make run`, esta petición:
   ```bash
   curl -s -X POST localhost:8000/chat/tools \
     -H "Content-Type: application/json" \
     -d '{"message": "¿Cuánto gasté en comida en noviembre de 2026 y cuánto es en USD?"}'
   ```
   devuelve 200 con `trace` de dos entradas (`query_spending`, `get_exchange_rate`) ambas `ok: true`, total de comida **281000** COP, y la forma exacta del contrato de la sección 3.
5. Importar cualquier módulo de `app/` **sin** `.env` ni variables de entorno no lanza errores (solo `create_app()` o `get_settings()` las exigen).
6. No queda código muerto: ningún archivo de la estructura antigua, ningún import sin usar.
7. Los dos documentos de la sección 10 existen y cumplen sus criterios.

---

## 12. Reporte final del agente ejecutor

Entregar en el mensaje final (no en un archivo): lista de archivos creados/modificados/eliminados; resultado de `make test-all` y `make lint`; resultado del humo manual (`curl`); diferencias entre el spec y lo implementado (si las hay) con su motivo; supuestos tomados; y pendientes o riesgos. Máximo 25 líneas.

---

## 13. Fuera de alcance (no implementar)

Autenticación, rate limiting, streaming, memoria/historial de conversación, migraciones con Alembic, persistencia de trazas, set de evals, usuario de DB de solo lectura, migración a la Responses API. Pueden aparecer solo como "futuro" en los diagramas y en la sección 7 del documento de arquitectura.
