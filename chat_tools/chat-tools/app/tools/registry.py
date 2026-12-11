from collections.abc import Iterable
from typing import Any

import openai

from app.tools.base import Tool


class ToolRegistry:
    def __init__(self, tools: Iterable[Tool]) -> None:
        self._tools: dict[str, Tool] = {}
        for tool in tools:
            if tool.name in self._tools:
                raise ValueError(f"Tool duplicada: {tool.name}")
            self._tools[tool.name] = tool

    def get(self, name: str) -> Tool | None:
        return self._tools.get(name)

    def openai_schemas(self) -> list[dict[str, Any]]:
        """Schemas strict generados desde los modelos Pydantic."""
        return [
            openai.pydantic_function_tool(t.args_model, name=t.name, description=t.description)
            for t in self._tools.values()
        ]