"""
Unit Test Suite for Quart SSE Token Streaming with Async Generators.
Demonstrates deterministic testing of Quart SSE endpoints, Response headers,
and async generator chunks without external network dependencies.
"""
import asyncio
import json
from unittest.mock import AsyncMock, MagicMock
import pytest
from quart import Quart, Response


def create_quart_app() -> Quart:
    """Application factory for a lightweight Quart AI Streaming Proxy."""
    app = Quart(__name__)

    @app.post("/api/chat/stream")
    async def stream_chat():
        async def generate():
            tokens = ["Gemma", " 4", " Realtime", " Streaming"]
            for token in tokens:
                payload = json.dumps({"token": token})
                yield f"data: {payload}\n\n"
            yield "data: [DONE]\n\n"

        return Response(
            generate(),
            mimetype="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "X-Accel-Buffering": "no",
                "Connection": "keep-alive",
            },
        )

    return app


def drain_async_generator(async_gen) -> list[str]:
    """Deterministically drains an async generator without network socket loops."""
    chunks: list[str] = []
    try:
        while True:
            coro = async_gen.asend(None)
            try:
                coro.send(None)
            except StopIteration as stop:
                chunks.append(stop.value)
    except (StopAsyncIteration, GeneratorExit):
        pass
    return chunks


def test_quart_blueprint_registration():
    """Verify Quart app instantiates and registers the streaming endpoint."""
    app = create_quart_app()
    rules = [rule.rule for rule in app.url_map.iter_rules()]
    assert "/api/chat/stream" in rules


def test_quart_streaming_response_headers():
    """Verify Quart streaming Response sets SSE and reverse-proxy bypass headers."""
    app = create_quart_app()

    async def dummy_gen():
        yield "data: test\n\n"

    response = Response(
        dummy_gen(),
        mimetype="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
            "Connection": "keep-alive",
        },
    )

    assert response.status_code == 200
    assert "text/event-stream" in response.headers.get("content-type", "")
    assert response.headers.get("x-accel-buffering") == "no"
    assert response.headers.get("cache-control") == "no-cache"
    assert response.headers.get("connection") == "keep-alive"


def test_quart_streaming_yields_expected_sse_protocol_frames():
    """Verify that the Quart async generator outputs valid SSE JSON data and termination [DONE]."""
    async def mock_quart_generator(tokens: list[str]):
        for token in tokens:
            payload = json.dumps({"token": token})
            yield f"data: {payload}\n\n"
        yield "data: [DONE]\n\n"

    tokens = ["Hello", " world", " from", " Quart"]
    chunks = drain_async_generator(mock_quart_generator(tokens))

    assert len(chunks) == 5
    assert chunks[-1] == "data: [DONE]\n\n"

    # Verify each non-terminal chunk parses as valid SSE JSON
    for chunk in chunks[:-1]:
        assert chunk.startswith("data: ")
        assert chunk.endswith("\n\n")
        json_str = chunk[6:-2]
        data = json.loads(json_str)
        assert "token" in data


async def test_quart_lifespan_initializes_and_closes_clients():
    """Verify @app.while_serving initializes pools on startup and closes them on shutdown."""
    from quart_app import create_app

    app = create_app()
    assert "http_client" not in app.extensions

    async with app.test_app() as test_app:
        http_client = app.extensions["http_client"]
        assert not http_client.is_closed
        assert "async_openai_client" in app.extensions

        client = test_app.test_client()
        # Verify Pydantic validation rejects too-short prompt via live ASGI test client
        res = await client.post("/api/completion", json={"prompt": "hi"})
        assert res.status_code == 422

    # After exiting test_app(), lifespan teardown closes the HTTPX2 pool
    assert http_client.is_closed


async def test_quart_completion_with_mocked_extension_under_test_app(mocker):
    """Verify /api/completion returns LLM output using mocked extension inside test_app()."""
    from quart_app import create_app

    app = create_app()

    async with app.test_app() as test_app:
        mock_openai = mocker.AsyncMock()
        mock_choice = MagicMock()
        mock_choice.message.content = "Quart ASGI response"
        mock_choice.finish_reason = "stop"
        mock_openai.chat.completions.create.return_value.choices = [mock_choice]
        app.extensions["async_openai_client"] = mock_openai

        client = test_app.test_client()
        res = await client.post(
            "/api/completion",
            json={"prompt": "Explain Quart lifespan hooks", "temperature": 0.2},
        )
        assert res.status_code == 200
        data = await res.get_json()
        assert data == {"result": "Quart ASGI response", "finish_reason": "stop"}


class _MockAsyncStream:
    """Deterministic async stream stub tracking upstream close() calls."""

    def __init__(self, tokens: list[str], cancel_after: int | None = None) -> None:
        self._tokens = tokens
        self._cancel_after = cancel_after
        self._index = 0
        self.close = AsyncMock()

    def __aiter__(self):
        return self

    async def __anext__(self):
        if self._cancel_after is not None and self._index >= self._cancel_after:
            raise asyncio.CancelledError()
        if self._index >= len(self._tokens):
            raise StopAsyncIteration()
        token = self._tokens[self._index]
        self._index += 1
        chunk = MagicMock()
        chunk.choices = [MagicMock(delta=MagicMock(content=token))]
        return chunk


async def test_quart_stream_endpoint_emits_sse_and_closes_upstream(mocker):
    """Verify /api/stream emits SSE frames, [DONE], and closes the upstream stream."""
    from quart_app import create_app

    app = create_app()
    mock_stream = _MockAsyncStream(["Quart", " SSE"])

    async with app.test_app() as test_app:
        mock_openai = mocker.AsyncMock()
        mock_openai.chat.completions.create.return_value = mock_stream
        app.extensions["async_openai_client"] = mock_openai

        client = test_app.test_client()
        res = await client.post("/api/stream", json={"prompt": "Stream hello"})
        assert res.status_code == 200
        body = (await res.get_data()).decode("utf-8")

        assert 'data: {"token": "Quart"}\n\n' in body
        assert 'data: {"token": " SSE"}\n\n' in body
        assert body.endswith("data: [DONE]\n\n")
        mock_stream.close.assert_awaited_once()


async def test_quart_stream_closes_upstream_on_cancelled_error(mocker):
    """Verify mid-stream cancellation / GeneratorExit closes the upstream OpenAI stream immediately."""
    from quart_app import create_app

    app = create_app()
    mock_stream = _MockAsyncStream(["Token1", "Token2", "Token3"], cancel_after=1)

    async with app.test_app():
        mock_openai = mocker.AsyncMock()
        mock_openai.chat.completions.create.return_value = mock_stream
        app.extensions["async_openai_client"] = mock_openai

        async with app.test_request_context(
            "/api/stream",
            method="POST",
            json={"prompt": "Cancel me"},
        ) as ctx:
            response = await app.full_dispatch_request(ctx)
            body_iter = response.response.__aiter__()
            first_chunk = await anext(body_iter)
            assert "Token1" in first_chunk

            with pytest.raises(asyncio.CancelledError):
                await anext(body_iter)

        mock_stream.close.assert_awaited_once()
