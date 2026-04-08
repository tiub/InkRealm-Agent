from __future__ import annotations

import asyncio
from pathlib import Path
from types import SimpleNamespace
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT.parent))

from agentflow.llm.base import ChatMessage, MessageRole
from agentflow.llm.openai_adapter import OpenAIAdapter


class EmptyAsyncStream:
    def __init__(self):
        self.response = SimpleNamespace(status_code=200)

    def __aiter__(self):
        return self

    async def __anext__(self):
        raise StopAsyncIteration


class FakeCompletions:
    def __init__(self, *, stream_result, completion_result):
        self.stream_result = stream_result
        self.completion_result = completion_result
        self.calls: list[dict] = []

    async def create(self, **kwargs):
        self.calls.append(dict(kwargs))
        if kwargs.get("stream"):
            return self.stream_result
        return self.completion_result


class FakeClient:
    def __init__(self, *, stream_result, completion_result):
        self.chat = SimpleNamespace(
            completions=FakeCompletions(
                stream_result=stream_result,
                completion_result=completion_result,
            )
        )


class ClosableFakeClient(FakeClient):
    def __init__(self):
        super().__init__(stream_result=EmptyAsyncStream(), completion_result=SimpleNamespace(choices=[]))
        self.closed = False

    async def close(self):
        self.closed = True


@pytest.mark.asyncio
async def test_chat_stream_surfaces_provider_error_when_stream_is_empty():
    adapter = OpenAIAdapter(model="kimi-k2", api_key="test", base_url="https://example.invalid")
    invalid_completion = SimpleNamespace(choices=None, status="439", msg="Your API Token has expired.")
    fake_client = FakeClient(stream_result=EmptyAsyncStream(), completion_result=invalid_completion)

    async def fake_ensure_client():
        return fake_client

    adapter._ensure_client = fake_ensure_client  # type: ignore[method-assign]

    with pytest.raises(RuntimeError, match="API Token"):
        await adapter.chat_stream(
            [ChatMessage(role=MessageRole.USER, content="test")],
        )

    assert len(fake_client.chat.completions.calls) == 2
    assert fake_client.chat.completions.calls[0]["stream"] is True
    assert "stream" not in fake_client.chat.completions.calls[1]


@pytest.mark.asyncio
async def test_chat_stream_falls_back_to_non_stream_content_when_stream_is_empty():
    adapter = OpenAIAdapter(model="kimi-k2", api_key="test", base_url="https://example.invalid")
    completion = SimpleNamespace(
        choices=[
            SimpleNamespace(
                message=SimpleNamespace(content="fallback content", tool_calls=None),
                finish_reason="stop",
            )
        ],
        usage=None,
        model="kimi-k2",
    )
    fake_client = FakeClient(stream_result=EmptyAsyncStream(), completion_result=completion)

    async def fake_ensure_client():
        return fake_client

    adapter._ensure_client = fake_ensure_client  # type: ignore[method-assign]
    tokens: list[str] = []

    response = await adapter.chat_stream(
        [ChatMessage(role=MessageRole.USER, content="test")],
        on_token=tokens.append,
    )

    assert response.content == "fallback content"
    assert response.finish_reason == "stop"
    assert response.tool_calls is None
    assert tokens == ["fallback content"]
    assert len(fake_client.chat.completions.calls) == 2


def test_extract_text_tool_calls_accepts_index_suffix_in_tool_name():
    tool_calls = OpenAIAdapter._extract_text_tool_calls(
        '[Tool Call] trad_xuanhuan_strategist_agent:0 arguments={"request":"expand world rules"}'
    )

    assert tool_calls is not None
    assert len(tool_calls) == 1
    assert tool_calls[0].name == "trad_xuanhuan_strategist_agent"
    assert tool_calls[0].get_arguments_dict() == {"request": "expand world rules"}


def test_extract_text_tool_calls_accepts_brace_payload_without_arguments_keyword():
    tool_calls = OpenAIAdapter._extract_text_tool_calls(
        '[Tool Call] list_project_agents:0 {"kind":"specialist"}'
    )

    assert tool_calls is not None
    assert len(tool_calls) == 1
    assert tool_calls[0].name == "list_project_agents"
    assert tool_calls[0].get_arguments_dict() == {"kind": "specialist"}


def test_extract_text_tool_calls_accepts_single_json_object_payload():
    tool_calls = OpenAIAdapter._extract_text_tool_calls(
        '{"name":"ensure_specialist_agent","arguments":{"specialty":"史学结构","invite_to_channel":true},"id":"ensure_specialist_agent:1"}'
    )

    assert tool_calls is not None
    assert len(tool_calls) == 1
    assert tool_calls[0].name == "ensure_specialist_agent"
    assert tool_calls[0].id == "ensure_specialist_agent:1"
    assert tool_calls[0].get_arguments_dict() == {"specialty": "史学结构", "invite_to_channel": True}


def test_ensure_client_returns_fresh_client_per_asyncio_run(monkeypatch: pytest.MonkeyPatch):
    created_clients: list[ClosableFakeClient] = []

    class FakeAsyncOpenAI:
        def __init__(self, **kwargs):
            client = ClosableFakeClient()
            created_clients.append(client)
            self.chat = client.chat
            self.close = client.close

    import openai

    monkeypatch.setattr(openai, "AsyncOpenAI", FakeAsyncOpenAI)

    adapter = OpenAIAdapter(model="kimi-k2", api_key="test", base_url="https://example.invalid")

    async def create_and_close_client():
        client = await adapter._ensure_client()
        await adapter._close_client(client)
        return client

    first_client = asyncio.run(create_and_close_client())
    second_client = asyncio.run(create_and_close_client())

    assert first_client is not second_client
    assert len(created_clients) == 2
    assert created_clients[0].closed is True
    assert created_clients[1].closed is True
