"""Tests for the provider-neutral LLM gateway and diagram parser."""

import json
from dataclasses import dataclass
from unittest.mock import patch

import pytest

from app.agent.orchestrator import (
    _extract_json,
    _validate_diagram_json,
    call_llm,
    extract_diagram_from_response,
)
from app.llm.exceptions import LLMToolSchemaError
from app.llm.gateway import _response_cache
from app.llm.providers import normalize_tools_for_chat_completions


class FakeResponse(dict):
    def __init__(self, content: str, prompt_tokens: int = 10, completion_tokens: int = 20):
        super().__init__(
            {
                "choices": [{"message": {"content": content, "role": "assistant"}}],
                "usage": {
                    "prompt_tokens": prompt_tokens,
                    "completion_tokens": completion_tokens,
                    "total_tokens": prompt_tokens + completion_tokens,
                },
            }
        )


@dataclass
class FakeProvider:
    provider_name: str
    responses: list

    def complete(self, *, model, messages, tools, timeout_seconds, **kwargs):
        if not self.responses:
            raise AssertionError("No fake response configured")
        response = self.responses.pop(0)
        self.last_call = {
            "model": model,
            "messages": messages,
            "tools": tools,
            "timeout_seconds": timeout_seconds,
            "kwargs": kwargs,
        }
        if isinstance(response, Exception):
            raise response
        return type("ProviderResponse", (), {"response": response, "latency_ms": 12.0})()


def build_provider_map():
    providers = {
        "openai": FakeProvider("openai", [FakeResponse("openai ok")]),
        "moonshot": FakeProvider("moonshot", [FakeResponse("kimi ok")]),
        "openrouter": FakeProvider("openrouter", [FakeResponse("fallback ok")]),
    }

    def _get_provider(name: str):
        return providers[name]

    return providers, _get_provider


@pytest.fixture(autouse=True)
def clear_gateway_cache():
    _response_cache.clear()


def test_extract_json_and_validation():
    payload = '{"nodes":[{"id":"x","label":"X","type":"INDEPENDENT"}],"edges":[]}'
    assert _extract_json(f"prefix {payload} suffix") == json.loads(payload)

    valid, reason = _validate_diagram_json(json.loads(payload))
    assert valid
    assert reason == ""


def test_normalize_tools_wraps_legacy_function_schema():
    tools = normalize_tools_for_chat_completions(
        [
            {
                "name": "extract_path_diagram",
                "description": "Extract a diagram",
                "parameters": {"type": "object", "properties": {}},
            }
        ]
    )

    assert tools == [
        {
            "type": "function",
            "function": {
                "name": "extract_path_diagram",
                "description": "Extract a diagram",
                "parameters": {"type": "object", "properties": {}},
            },
        }
    ]


def test_normalize_tools_keeps_valid_function_tool():
    tools = normalize_tools_for_chat_completions(
        [
            {
                "type": "function",
                "function": {
                    "name": "extract_path_diagram",
                    "description": "Extract a diagram",
                    "parameters": {"type": "object", "properties": {}, "required": []},
                },
            }
        ]
    )

    assert tools[0]["type"] == "function"
    assert tools[0]["function"]["name"] == "extract_path_diagram"


def test_normalize_tools_rejects_invalid_tool():
    with pytest.raises(LLMToolSchemaError):
        normalize_tools_for_chat_completions([{"foo": "bar"}])


def test_call_llm_defaults_to_openai(monkeypatch):
    providers, get_provider = build_provider_map()
    monkeypatch.setattr("app.llm.gateway.get_provider", get_provider)

    response, log = call_llm([{"role": "user", "content": "hi"}])

    assert response["choices"][0]["message"]["content"] == "openai ok"
    assert log.provider_used == "openai"
    assert providers["openai"].last_call["model"] == "gpt-5.5"


def test_call_llm_resolves_kimi_model_option(monkeypatch):
    providers, get_provider = build_provider_map()
    monkeypatch.setattr("app.llm.gateway.get_provider", get_provider)

    response, log = call_llm(
        [{"role": "user", "content": "hi"}],
        model_option="kimi-k2.6",
    )

    assert response["choices"][0]["message"]["content"] == "kimi ok"
    assert log.provider_used == "moonshot"
    assert providers["moonshot"].last_call["model"] == "kimi-k2.6"


def test_call_llm_falls_back_once(monkeypatch):
    openai = FakeProvider("openai", [Exception("HTTP 429 Too Many Requests")])
    openrouter = FakeProvider("openrouter", [FakeResponse("fallback ok")])

    def _get_provider(name: str):
        return {"openai": openai, "openrouter": openrouter}[name]

    monkeypatch.setattr("app.llm.gateway.get_provider", _get_provider)
    monkeypatch.setattr("app.llm.gateway.time.sleep", lambda *_: None)

    response, log = call_llm(
        [{"role": "user", "content": "hi"}],
        provider="openai",
        model="gpt-5.5",
        fallback_provider="openrouter",
        fallback_model="openrouter/free",
        max_attempts=1,
    )

    assert response["choices"][0]["message"]["content"] == "fallback ok"
    assert log.fallback_triggered is True
    assert openai.last_call["model"] == "gpt-5.5"
    assert openrouter.last_call["model"] == "openrouter/free"


def test_extract_diagram_from_response():
    response = {
        "choices": [
            {
                "message": {
                    "content": json.dumps(
                        {
                            "nodes": [
                                {"id": "x", "label": "X", "type": "INDEPENDENT"},
                            ],
                            "edges": [],
                        }
                    )
                }
            }
        ]
    }

    diagram, error = extract_diagram_from_response(response)
    assert error is None
    assert diagram["nodes"][0]["id"] == "x"
