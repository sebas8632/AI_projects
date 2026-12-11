from types import SimpleNamespace
from unittest.mock import AsyncMock

import openai
import pytest
from pydantic import BaseModel

from app.application.contracts import (
    FinalAnswer,
    Message,
    ToolCall,
    ToolDefinition,
)
from app.domain.errors import LLMProviderError
from app.infrastructure.llm.openai_client import (
    OpenAIChatClient,
    to_llm_turn,
    to_openai_messages,
    to_openai_tools,
)


class _Args(BaseModel):
    x: int


def _fn_call(call_id: str = "c1", name: str = "t", args: str = '{"x": 1}'):
    return SimpleNamespace(id=call_id, function=SimpleNamespace(name=name, arguments=args))


def _message(**kw):
    base = {"tool_calls": None, "parsed": None, "refusal": None, "content": None}
    return SimpleNamespace(**{**base, **kw})


def test_messages_with_tool_calls_and_tool_result():
    msgs = [
        Message(role="user", content="hi"),
        Message(
            role="assistant",
            tool_calls=[ToolCall(id="c1", name="t", arguments="{}")],
        ),
        Message(role="tool", content="{}", tool_call_id="c1"),
    ]
    out = to_openai_messages(msgs)
    assert out[0] == {"role": "user", "content": "hi"}
    assert out[1]["tool_calls"] == [
        {"id": "c1", "type": "function", "function": {"name": "t", "arguments": "{}"}}
    ]
    assert out[2]["tool_call_id"] == "c1"


def test_tool_definition_becomes_strict_function_tool():
    (tool,) = to_openai_tools([ToolDefinition("t", "desc", _Args)])
    assert tool["function"]["name"] == "t"
    assert tool["function"]["description"] == "desc"
    assert tool["function"]["strict"] is True


def test_turn_with_tool_calls():
    turn = to_llm_turn(_message(tool_calls=[_fn_call()]))
    assert turn.tool_calls == [ToolCall(id="c1", name="t", arguments='{"x": 1}')]
    assert turn.final is None


def test_turn_with_parsed_answer():
    final = FinalAnswer(answer="hola", figures=[], tools_used=[])
    turn = to_llm_turn(_message(parsed=final, content="{}"))
    assert turn.tool_calls == []
    assert turn.final == final


def test_turn_with_refusal():
    turn = to_llm_turn(_message(refusal="no"))
    assert turn.refusal == "no"
    assert turn.final is None


def _client_with(parse: AsyncMock) -> OpenAIChatClient:
    sdk = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(parse=parse)))
    return OpenAIChatClient(sdk, "model-x")  # type: ignore[arg-type]


def _completion(message):
    return SimpleNamespace(choices=[SimpleNamespace(message=message)])


async def test_without_tools_omits_tools_and_parallel_tool_calls():
    parse = AsyncMock(return_value=_completion(_message(parsed=None)))
    await _client_with(parse).complete([Message(role="user", content="hi")], [])
    kwargs = parse.await_args.kwargs
    assert "tools" not in kwargs
    assert "parallel_tool_calls" not in kwargs
    assert kwargs["response_format"] is FinalAnswer


async def test_with_tools_sends_tools_and_disables_parallel_calls():
    parse = AsyncMock(return_value=_completion(_message()))
    await _client_with(parse).complete(
        [Message(role="user", content="hi")], [ToolDefinition("t", "d", _Args)]
    )
    kwargs = parse.await_args.kwargs
    assert len(kwargs["tools"]) == 1
    assert kwargs["parallel_tool_calls"] is False


async def test_provider_errors_are_wrapped():
    parse = AsyncMock(side_effect=openai.OpenAIError("boom secret-key"))
    with pytest.raises(LLMProviderError) as info:
        await _client_with(parse).complete([Message(role="user", content="hi")], [])
    assert "secret" not in str(info.value)
