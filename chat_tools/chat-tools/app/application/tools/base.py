from typing import ClassVar, Protocol

from pydantic import BaseModel


class Tool(Protocol):
    name: ClassVar[str]
    description: ClassVar[str]
    args_model: ClassVar[type[BaseModel]]

    async def run(self, args: BaseModel) -> BaseModel: ...
