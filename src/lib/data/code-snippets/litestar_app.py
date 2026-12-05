"""
Litestar Reference Implementation
Demonstrates Async Controller, ASGI Lifespan, Dependency Injection (Provide), and Pydantic DTOs.
"""
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
import os
from litestar import Controller, Litestar, post, status_codes
from litestar.datastructures import State
from litestar.di import Provide
from pydantic import BaseModel, Field
from openai import AsyncOpenAI


class PromptPayload(BaseModel):
    prompt: str = Field(..., min_length=3, max_length=1000)
    temperature: float = Field(default=0.7, ge=0.0, le=1.0)


class CompletionResult(BaseModel):
    result: str
    model: str


class AIController(Controller):
    path = "/api"

    @post("/completion", status_code=status_codes.HTTP_200_OK)
    async def create_completion(
        self,
        data: PromptPayload,
        client: AsyncOpenAI,
    ) -> CompletionResult:
        response = await client.chat.completions.create(
            model="gemma-4-e4b-it",
            messages=[{"role": "user", "content": data.prompt}],
            temperature=data.temperature,
        )
        return CompletionResult(
            result=response.choices[0].message.content or "",
            model="gemma-4-e4b-it",
        )


@asynccontextmanager
async def lifespan(app: Litestar) -> AsyncGenerator[None, None]:
    client = AsyncOpenAI(api_key=os.environ.get("OPENAI_API_KEY", "test-placeholder-key"))
    app.state.openai_client = client
    try:
        yield
    finally:
        await client.close()


def provide_openai(state: State) -> AsyncOpenAI:
    return state.openai_client


app = Litestar(
    route_handlers=[AIController],
    lifespan=[lifespan],
    dependencies={"client": Provide(provide_openai, sync_to_thread=False)},
)
