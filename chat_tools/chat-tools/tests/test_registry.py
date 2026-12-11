import pytest
from pydantic import BaseModel

from app.tools import ToolRegistry


class EchoArgs(BaseModel):
    text: str


class EchoTool:
    name = "echo"
    description = "Returns the given text"
    args_model = EchoArgs

    async def run(self, args: EchoArgs) -> EchoArgs:
        return args


def test_generates_openai_schema():
    schemas = ToolRegistry([EchoTool()]).openai_schemas()
    assert schemas[0]["function"]["name"] == "echo"


def test_rejects_duplicate_tools():
    with pytest.raises(ValueError):
        ToolRegistry([EchoTool(), EchoTool()])