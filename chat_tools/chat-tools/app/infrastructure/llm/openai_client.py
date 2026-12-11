from collections.abc import Sequence
from typing import Any

import openai
from openai import AsyncOpenAI

from app.application.contracts import FinalAnswer, LLMTurn, Message, ToolCall, ToolDefinition
from app.application.ports import LLMClient
from app.domain.errors import LLMProviderError


def to_openai_messages(messages: Sequence[Message]) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    for m in messages:
        item: dict[str, Any] = {"role": m.role, "content": m.content}
        if m.tool_calls:
            item["tool_calls"] = [
                {
                    "id": tc.id,
                    "type": "function",
                    "function": {"name": tc.name, "arguments": tc.arguments},
                }
                for tc in m.tool_calls
            ]
        if m.tool_call_id is not None:
            item["tool_call_id"] = m.tool_call_id
        result.append(item)
    return result


def to_openai_tools(tools: Sequence[ToolDefinition]) -> list[Any]:
    return [
        openai.pydantic_function_tool(t.args_model, name=t.name, description=t.description)
        for t in tools
    ]


def to_llm_turn(message: Any) -> LLMTurn:
    tool_calls = [
        ToolCall(id=tc.id, name=tc.function.name, arguments=tc.function.arguments)
        for tc in (message.tool_calls or [])
    ]
    return LLMTurn(
        tool_calls=tool_calls,
        final=message.parsed if not tool_calls else None,
        refusal=message.refusal,
        content=message.content,
    )


class OpenAIChatClient(LLMClient):
    def __init__(self, client: AsyncOpenAI, model: str) -> None:
        self._client = client
        self._model = model

    async def complete(
        self, messages: Sequence[Message], tools: Sequence[ToolDefinition]
    ) -> LLMTurn:
        kwargs: dict[str, Any] = {
            "model": self._model,
            "messages": to_openai_messages(messages),
            "response_format": FinalAnswer,
        }
        if tools:
            # The API rejects empty `tools` / `parallel_tool_calls`, so only send them if used.
            kwargs["tools"] = to_openai_tools(tools)
            kwargs["parallel_tool_calls"] = False
        try:
            completion = await self._client.chat.completions.parse(**kwargs)
        except openai.OpenAIError as exc:
            raise LLMProviderError() from exc
        return to_llm_turn(completion.choices[0].message)
