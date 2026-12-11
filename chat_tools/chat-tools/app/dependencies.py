from fastapi import Depends, Request
from openai import AsyncOpenAI
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.tools import ToolRegistry
from app.tools.fx import ExchangeRateTool
from app.tools.transactions import QuerySpendingTool


def get_llm(request: Request) -> AsyncOpenAI:
    return request.app.state.llm


def get_registry(
    request: Request,
    session: AsyncSession = Depends(get_session),
) -> ToolRegistry:
    # Único lugar donde se decide qué tools existen y con qué dependencias.
    return ToolRegistry(
        [
            QuerySpendingTool(session),
            ExchangeRateTool(request.app.state.http),
        ]
    )