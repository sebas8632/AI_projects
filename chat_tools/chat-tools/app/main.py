from contextlib import asynccontextmanager

import httpx
from fastapi import Depends, FastAPI, HTTPException
from openai import AsyncOpenAI

from app.config import settings
from app.db import engine
from app.dependencies import get_llm, get_registry
from app.schemas import ChatRequest, ChatResponse
from app.services.agent import AgentError, run_agent
from app.tools import ToolRegistry


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.http = httpx.AsyncClient(base_url=settings.fx_base_url, timeout=10)
    app.state.llm = AsyncOpenAI(api_key=settings.openai_api_key)
    yield
    await app.state.http.aclose()
    await app.state.llm.close()
    await engine.dispose()


app = FastAPI(title="Chat Tools", lifespan=lifespan)


@app.post("/chat/tools", response_model=ChatResponse)
async def chat_tools(
    body: ChatRequest,
    llm: AsyncOpenAI = Depends(get_llm),
    registry: ToolRegistry = Depends(get_registry),
) -> ChatResponse:
    try:
        answer, trace = await run_agent(body.message, llm, registry)
    except AgentError as e:
        raise HTTPException(status_code=502, detail=str(e))
    return ChatResponse(answer=answer, trace=trace)