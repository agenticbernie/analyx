from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any

from openai import OpenAI

from .exceptions import LLMConfigurationError, LLMToolSchemaError

OPENAI_API_BASE = "https://api.openai.com/v1"
MOONSHOT_API_BASE = "https://api.moonshot.ai/v1"
OPENROUTER_API_BASE = "https://openrouter.ai/api/v1"


def _default_tool_parameters() -> dict[str, Any]:
    return {"type": "object", "properties": {}, "required": []}


def normalize_tools_for_chat_completions(
    tools: list[dict] | None,
) -> list[dict] | None:
    if tools is None:
        return None

    normalized: list[dict] = []
    for tool in tools:
        # Legacy tool dicts were stored as bare function schemas.
        if not isinstance(tool, dict):
            raise LLMToolSchemaError("Tool definitions must be objects.")

        if tool.get("type") == "function" and isinstance(tool.get("function"), dict):
            function = dict(tool["function"])
            function.setdefault("parameters", _default_tool_parameters())
            normalized.append({"type": "function", "function": function})
            continue

        if "name" in tool and "parameters" in tool:
            function = {
                "name": tool["name"],
                "description": tool.get("description", ""),
                "parameters": tool.get("parameters") or _default_tool_parameters(),
            }
            normalized.append({"type": "function", "function": function})
            continue

        raise LLMToolSchemaError(
            "Invalid tool schema. Expected either a function tool or a legacy function dict."
        )

    return normalized


@dataclass
class ProviderResponse:
    response: dict[str, Any]
    latency_ms: float


class BaseProvider:
    provider_name: str = ""

    def __init__(self, api_key: str | None, base_url: str | None = None) -> None:
        if not api_key:
            raise LLMConfigurationError(f"{self.provider_name or 'LLM'} API key is missing.")
        self.client = OpenAI(api_key=api_key, base_url=base_url or None)

    def complete(
        self,
        *,
        model: str,
        messages: list[dict[str, str]],
        tools: list[dict] | None,
        timeout_seconds: int,
        **kwargs: Any,
    ) -> ProviderResponse:
        request_kwargs: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "timeout": timeout_seconds,
        }
        normalized_tools = normalize_tools_for_chat_completions(tools)
        if normalized_tools:
            request_kwargs["tools"] = normalized_tools
        request_kwargs.update(self.request_kwargs(**kwargs))
        response = self.client.chat.completions.create(**request_kwargs)
        payload = response.model_dump() if hasattr(response, "model_dump") else dict(response)
        return ProviderResponse(response=payload, latency_ms=0.0)

    def request_kwargs(self, **kwargs: Any) -> dict[str, Any]:
        return kwargs


class OpenAIProvider(BaseProvider):
    provider_name = "openai"

    def __init__(self, api_key: str | None = None) -> None:
        super().__init__(api_key or os.getenv("OPENAI_API_KEY"), OPENAI_API_BASE)


class MoonshotProvider(BaseProvider):
    provider_name = "moonshot"

    def __init__(self, api_key: str | None = None) -> None:
        super().__init__(api_key or os.getenv("MOONSHOT_API_KEY"), MOONSHOT_API_BASE)

    def request_kwargs(self, **kwargs: Any) -> dict[str, Any]:
        # Moonshot's tool calling can misbehave with extra reasoning settings.
        return {"extra_body": {"thinking": {"type": "disabled"}}}


class OpenRouterProvider(BaseProvider):
    provider_name = "openrouter"

    def __init__(self, api_key: str | None = None) -> None:
        super().__init__(api_key or os.getenv("OPENROUTER_API_KEY"), OPENROUTER_API_BASE)


def get_provider(provider_name: str) -> BaseProvider:
    normalized = (provider_name or "openai").lower()
    if normalized == "openai":
        return OpenAIProvider()
    if normalized in {"moonshot", "kimi"}:
        return MoonshotProvider()
    if normalized == "openrouter":
        return OpenRouterProvider()
    raise LLMConfigurationError(f"Unsupported provider: {provider_name}")
