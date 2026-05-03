"""
OpenAI-compatible async adapter.
"""

import ast
import asyncio
import json
import re
from typing import Any, Callable, Dict, List, Optional, Union

from .base import BaseLLM, ChatMessage, LLMResponse, ToolCall


class OpenAIAdapter(BaseLLM):
    def __init__(
        self,
        model: str = "gpt-4",
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        organization: Optional[str] = None,
        temperature: float = 1.0,
        max_tokens: Optional[int] = None,
        **kwargs,
    ):
        fallback_models = kwargs.pop("fallback_models", None)
        self.request_timeout = kwargs.pop("request_timeout", 45.0)
        super().__init__(
            model=model,
            temperature=temperature,
            max_tokens=max_tokens,
            **kwargs,
        )
        self.api_key = api_key
        self.base_url = base_url
        self.organization = organization
        self.fallback_models = [
            item for item in (fallback_models or []) if isinstance(item, str) and item
        ]
        self._client = None

    def _sanitize_request_params(self, params: Dict[str, Any]) -> Dict[str, Any]:
        cleaned = dict(params)
        cleaned.pop("request_timeout", None)
        cleaned.pop("timeout", None)
        return cleaned

    async def _ensure_client(self) -> Any:
        """
        Create a fresh AsyncOpenAI client for the current call.

        The runtime executes adapter calls through `asyncio.run(...)`, which means each
        request gets a fresh event loop. Reusing one AsyncOpenAI/httpx async client across
        those loops causes "Event loop is closed" on the next request.
        """
        try:
            from openai import AsyncOpenAI
        except ImportError as e:
            raise ImportError(
                "OpenAI adapter requires the 'openai' package. "
                "Install it with: pip install agentflow[openai]"
            ) from e

        client_kwargs: Dict[str, Any] = {}
        if self.api_key:
            client_kwargs["api_key"] = self.api_key
        if self.base_url:
            client_kwargs["base_url"] = self.base_url
        if self.organization:
            client_kwargs["organization"] = self.organization
        if self.request_timeout:
            client_kwargs["timeout"] = self.request_timeout

        self._client = AsyncOpenAI(**client_kwargs)
        return self._client

    async def _close_client(self, client: Any) -> None:
        close_method = getattr(client, "close", None)
        if close_method is None:
            if self._client is client:
                self._client = None
            return
        try:
            await close_method()
        except Exception:
            pass
        finally:
            if self._client is client:
                self._client = None

    @staticmethod
    def _invalid_response_error(status: Any, message: Any) -> RuntimeError:
        status_text = str(status) if status is not None else ""
        message_text = str(message) if message is not None else ""
        normalized_message = message_text.lower()
        if status_text == "439" or "api token has expired" in normalized_message:
            return RuntimeError("模型服务 API Token 已过期，请更新 `.env` 中的 `API_KEY`。")

        detail_parts = []
        if status is not None:
            detail_parts.append(f"status={status}")
        if message:
            detail_parts.append(f"message={message}")
        if detail_parts:
            return RuntimeError(
                "OpenAI-compatible API returned an invalid completion response: "
                + ", ".join(detail_parts)
            )
        return RuntimeError("OpenAI-compatible API returned no completion choices.")

    @staticmethod
    def _raise_for_invalid_response(response: Any) -> None:
        choices = getattr(response, "choices", None)
        if choices:
            return

        status = getattr(response, "status", None)
        message = getattr(response, "msg", None) or getattr(response, "message", None)
        raise OpenAIAdapter._invalid_response_error(status, message)

    @staticmethod
    def _coerce_tool_arguments(arguments_text: str) -> Union[str, Dict[str, Any]]:
        stripped = arguments_text.strip()
        if not stripped:
            return {}
        try:
            return json.loads(stripped)
        except json.JSONDecodeError:
            pass
        try:
            parsed = ast.literal_eval(stripped)
            if isinstance(parsed, dict):
                return parsed
        except (ValueError, SyntaxError):
            pass
        return stripped

    @staticmethod
    def _normalize_text_tool_name(raw_name: str) -> str:
        stripped = raw_name.strip()
        match = re.match(r"^([A-Za-z0-9_.-]+?)(?::\d+)?$", stripped)
        return match.group(1) if match else stripped

    @classmethod
    def _tool_call_from_mapping(
        cls,
        payload: Dict[str, Any],
        *,
        default_id: str,
    ) -> Optional[ToolCall]:
        raw_name = payload.get("tool_name") or payload.get("tool") or payload.get("name")
        if not isinstance(raw_name, str) or not raw_name.strip():
            return None

        arguments = payload.get("arguments")
        if arguments is None:
            arguments = payload.get("parameters")
        if arguments is None:
            arguments = payload.get("args")
        if isinstance(arguments, str):
            arguments = cls._coerce_tool_arguments(arguments)
        if arguments is None:
            arguments = {}

        call_id = payload.get("tool_call_id") or payload.get("id") or default_id
        return ToolCall(
            id=str(call_id),
            name=cls._normalize_text_tool_name(raw_name),
            arguments=arguments,
        )

    @classmethod
    def _extract_text_tool_calls(cls, content: str) -> Optional[List[ToolCall]]:
        stripped_content = content.strip()
        if not stripped_content:
            return None

        try:
            parsed = json.loads(stripped_content)
        except json.JSONDecodeError:
            parsed = None

        if isinstance(parsed, dict):
            tool_call = cls._tool_call_from_mapping(parsed, default_id="text-tool-call-1")
            if tool_call is not None:
                return [tool_call]
        elif isinstance(parsed, list):
            tool_calls_from_list: List[ToolCall] = []
            for index, item in enumerate(parsed):
                if not isinstance(item, dict):
                    continue
                tool_call = cls._tool_call_from_mapping(item, default_id=f"text-tool-call-{index + 1}")
                if tool_call is not None:
                    tool_calls_from_list.append(tool_call)
            if tool_calls_from_list:
                return tool_calls_from_list

        pattern = re.compile(r"^\[Tool Call\]\s+([A-Za-z0-9_.-]+)(?::\d+)?(?:\s+arguments=|\s+)(.+)$")
        tool_calls: List[ToolCall] = []
        for index, raw_line in enumerate(stripped_content.splitlines()):
            line = raw_line.strip()
            if not line:
                continue
            match = pattern.match(line)
            if match is None:
                continue
            tool_calls.append(
                ToolCall(
                    id=f"text-tool-call-{index + 1}",
                    name=cls._normalize_text_tool_name(match.group(1)),
                    arguments=cls._coerce_tool_arguments(match.group(2)),
                )
            )
        return tool_calls or None

    @staticmethod
    def _is_retryable_error(exc: Exception) -> bool:
        message = str(exc)
        return "status=449" in message or "status=429" in message or "rate limit" in message.lower()

    async def chat(
        self,
        messages: List[ChatMessage],
        tools: Optional[List[Dict[str, Any]]] = None,
        **kwargs,
    ) -> LLMResponse:
        client = await self._ensure_client()
        try:
            params = self._sanitize_request_params(self._merge_kwargs(**kwargs))
            params["messages"] = self._convert_messages(messages)
            if tools:
                params["tools"] = tools

            response = None
            last_error: Optional[Exception] = None
            candidate_models = [self.model, *[item for item in self.fallback_models if item != self.model]]
            for attempt in range(3):
                active_model = candidate_models[min(attempt, len(candidate_models) - 1)]
                try:
                    response = await client.chat.completions.create(**{**params, "model": active_model})
                    self._raise_for_invalid_response(response)
                    break
                except Exception as exc:
                    last_error = exc
                    if attempt >= 2 or not self._is_retryable_error(exc):
                        raise
                    await asyncio.sleep(1.0 * (attempt + 1))

            if response is None:
                raise last_error or RuntimeError("OpenAI-compatible API returned no completion response.")

            choice = response.choices[0]
            message = choice.message

            usage = None
            if response.usage:
                usage = {
                    "prompt_tokens": response.usage.prompt_tokens,
                    "completion_tokens": response.usage.completion_tokens,
                    "total_tokens": response.usage.total_tokens,
                }

            tool_calls = None
            if hasattr(message, "tool_calls") and message.tool_calls:
                tool_calls = [
                    ToolCall(
                        id=tc.id,
                        name=tc.function.name,
                        arguments=tc.function.arguments,
                    )
                    for tc in message.tool_calls
                ]

            if tool_calls is None and isinstance(message.content, str):
                tool_calls = self._extract_text_tool_calls(message.content)

            return LLMResponse(
                content=message.content or "",
                finish_reason="tool_calls" if tool_calls else (choice.finish_reason or "unknown"),
                usage=usage,
                model=response.model,
                tool_calls=tool_calls,
            )
        finally:
            await self._close_client(client)

    async def chat_stream(
        self,
        messages: List[ChatMessage],
        tools: Optional[List[Dict[str, Any]]] = None,
        on_token: Optional[Callable[[str], None]] = None,
        **kwargs,
    ) -> LLMResponse:
        client = await self._ensure_client()
        try:
            params = self._sanitize_request_params(self._merge_kwargs(**kwargs))
            params["messages"] = self._convert_messages(messages)
            params["stream"] = True
            if tools:
                params["tools"] = tools

            stream = None
            last_error: Optional[Exception] = None
            candidate_models = [self.model, *[item for item in self.fallback_models if item != self.model]]
            for attempt in range(3):
                active_model = candidate_models[min(attempt, len(candidate_models) - 1)]
                try:
                    stream = await client.chat.completions.create(**{**params, "model": active_model})
                    if hasattr(stream, "choices") and not hasattr(stream, "__aiter__"):
                        self._raise_for_invalid_response(stream)
                    break
                except Exception as exc:
                    last_error = exc
                    if attempt >= 2 or not self._is_retryable_error(exc):
                        raise
                    await asyncio.sleep(1.0 * (attempt + 1))

            if stream is None:
                raise last_error or RuntimeError("OpenAI-compatible API returned no streaming response.")

            full_content = ""
            tool_calls_buffer: Dict[int, Dict[str, Any]] = {}
            has_tool_calls = False

            async for chunk in stream:
                if not chunk.choices or not chunk.choices[0].delta:
                    continue

                delta = chunk.choices[0].delta
                if delta.tool_calls:
                    has_tool_calls = True
                    for tc in delta.tool_calls:
                        idx = tc.index
                        if idx not in tool_calls_buffer:
                            tool_calls_buffer[idx] = {"id": "", "name": "", "arguments": ""}
                        if tc.id:
                            tool_calls_buffer[idx]["id"] = tc.id
                        if tc.function and tc.function.name:
                            tool_calls_buffer[idx]["name"] = tc.function.name
                        if tc.function and tc.function.arguments:
                            tool_calls_buffer[idx]["arguments"] += tc.function.arguments
                elif delta.content:
                    full_content += delta.content
                    if on_token:
                        on_token(delta.content)

            tool_calls_list = None
            if has_tool_calls and tool_calls_buffer:
                tool_calls_list = []
                for idx in sorted(tool_calls_buffer.keys()):
                    data = tool_calls_buffer[idx]
                    tool_calls_list.append(
                        ToolCall(
                            id=data["id"],
                            name=data["name"],
                            arguments=data["arguments"],
                        )
                    )

            if not has_tool_calls and full_content:
                tool_calls_list = self._extract_text_tool_calls(full_content)
                if tool_calls_list:
                    has_tool_calls = True

            if not has_tool_calls and not full_content.strip():
                for fallback_try in range(2):
                    fallback_response = await self.chat(messages, tools=tools, **kwargs)
                    if fallback_response.has_tool_calls():
                        return fallback_response
                    if fallback_response.content.strip():
                        if on_token:
                            on_token(fallback_response.content)
                        return fallback_response
                    if fallback_try == 0:
                        await asyncio.sleep(2.0)
                        continue
                    raise RuntimeError("OpenAI-compatible API returned an empty completion response.")

            return LLMResponse(
                content=full_content,
                finish_reason="tool_calls" if has_tool_calls else "stop",
                tool_calls=tool_calls_list,
            )
        finally:
            await self._close_client(client)

    @property
    def client(self) -> Any:
        return self._client
