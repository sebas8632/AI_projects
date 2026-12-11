from dataclasses import dataclass
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ToolCall(StrictModel):
    id: str
    name: str
    arguments: str  # raw JSON string produced by the LLM


class Message(StrictModel):
    role: Literal["system", "user", "assistant", "tool"]
    content: str | None = None
    tool_calls: list[ToolCall] | None = None
    tool_call_id: str | None = None


@dataclass(frozen=True)
class ToolDefinition:
    name: str
    description: str
    args_model: type[BaseModel]


class KeyFigure(StrictModel):
    label: str
    value: float
    currency: str


class FinalAnswer(StrictModel):
    answer: str = Field(description="Answer for the user, in Spanish")
    figures: list[KeyFigure]
    tools_used: list[str]


class ToolTrace(BaseModel):
    name: str
    arguments: dict[str, Any]
    ok: bool
    error: str | None = None


@dataclass(frozen=True)
class LLMTurn:
    tool_calls: list[ToolCall]  # empty when this is the final answer
    final: FinalAnswer | None  # present only when there are no tool calls
    refusal: str | None = None
    content: str | None = None  # assistant text, re-injected into the history
