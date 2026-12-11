import json
from datetime import date

from openai import AsyncOpenAI
from pydantic import ValidationError

from app.config import settings
from app.schemas import FinalAnswer, ToolTrace
from app.tools import ToolRegistry
import logging
logger = logging.getLogger("uvicorn.error")

SYSTEM_PROMPT = """Eres un asistente de finanzas personales. Hoy es {today}.
Los montos de la base de datos están en COP.
Usa query_spending para datos de gastos y get_exchange_rate para convertir monedas.
Nunca inventes cifras: toda cifra debe venir del resultado de una tool."""


class AgentError(Exception):
    pass


def _safe_json(raw: str) -> dict:
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return {"_raw": raw}


async def _execute(
    registry: ToolRegistry, name: str, raw_args: str
) -> tuple[str, ToolTrace]:
    tool = registry.get(name)
    if tool is None:
        return (
            json.dumps({"error": f"tool desconocida: {name}"}),
            ToolTrace(name=name, arguments={}, ok=False, error="unknown tool"),
        )
    try:
        args = tool.args_model.model_validate_json(raw_args)  # capa 2
        result = await tool.run(args)
        return (
            result.model_dump_json(),
            ToolTrace(name=name, arguments=args.model_dump(mode="json"), ok=True),
        )
    except ValidationError as e:
        payload = {"error": "argumentos inválidos", "details": e.errors(include_url=False)}
        return (
            json.dumps(payload, default=str),
            ToolTrace(name=name, arguments=_safe_json(raw_args), ok=False, error=str(e)),
        )
    except Exception as e:
        return (
            json.dumps({"error": str(e)}),
            ToolTrace(name=name, arguments=_safe_json(raw_args), ok=False, error=str(e)),
        )


async def run_agent(
    message: str, llm: AsyncOpenAI, registry: ToolRegistry
) -> tuple[FinalAnswer, list[ToolTrace]]:
    messages: list[dict] = [
        {"role": "system", "content": SYSTEM_PROMPT.format(today=date.today())},
        {"role": "user", "content": message},
    ]
    tools = registry.openai_schemas()
    trace: list[ToolTrace] = []

    for _ in range(settings.max_tool_iterations):
        completion = await llm.chat.completions.parse(
            model=settings.llm_model,
            messages=messages,
            tools=tools,
            response_format=FinalAnswer,
            parallel_tool_calls=False,
        )
        msg = completion.choices[0].message

        if msg.refusal:
            raise AgentError(f"El modelo rechazó la solicitud: {msg.refusal}")

        if not msg.tool_calls:
            if msg.parsed is None:
                raise AgentError("El modelo no devolvió un FinalAnswer válido")
            return msg.parsed, trace

        messages.append(
            {
                "role": "assistant",
                "content": msg.content,
                "tool_calls": [
                    {
                        "id": tc.id,
                        "type": "function",
                        "function": {
                            "name": tc.function.name,
                            "arguments": tc.function.arguments,
                        },
                    }
                    for tc in msg.tool_calls
                ],
            }
        )
        for tc in msg.tool_calls:

            content, t = await _execute(registry, tc.function.name, tc.function.arguments)
            logger.warning("TOOL %s args=%s ok=%s result=%s", tc.function.name, tc.function.arguments, t.ok, content[:500])
            trace.append(t)
            messages.append({"role": "tool", "tool_call_id": tc.id, "content": content})

    raise AgentError("Se superó el máximo de iteraciones de tools")