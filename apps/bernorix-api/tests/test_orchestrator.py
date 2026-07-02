"""Tests for the LiteLLM-based orchestrator with fallback logic.

All actual HTTP calls to OpenRouter are mocked via ``unittest.mock``.
"""

import json
import time
from unittest.mock import MagicMock, patch

import pytest

from app.agent.orchestrator import (
    _cache_get,
    _cache_key,
    _cache_set,
    _extract_json,
    _is_429_error,
    _litellm_model_name,
    _is_timeout,
    _retry_after_seconds,
    _response_cache,
    _validate_diagram_json,
    call_llm,
    extract_diagram_from_response,
)
from app.agent.router import RoutingConfig


# ── _extract_json tests ─────────────────────────────────────────

class TestExtractJson:

    def test_extracts_simple_json(self):
        text = 'Some prefix text {"nodes": [], "edges": []} suffix text'
        result = _extract_json(text)
        assert result == {"nodes": [], "edges": []}

    def test_extracts_json_from_code_block(self):
        text = "Here is the diagram:\n```json\n{\"nodes\": [], \"edges\": []}\n```"
        result = _extract_json(text)
        assert result == {"nodes": [], "edges": []}

    def test_returns_none_for_no_json(self):
        assert _extract_json("Just plain text") is None

    def test_returns_none_for_malformed_json(self):
        assert _extract_json("{broken json}") is None

    def test_handles_nested_json(self):
        text = 'The model is: {"nodes": [{"id": "x", "label": "X", "type": "INDEPENDENT"}], "edges": []}'
        result = _extract_json(text)
        assert result["nodes"][0]["id"] == "x"

    def test_extracts_first_json_when_multiple(self):
        text = '{"first": true} and then {"second": true}'
        result = _extract_json(text)
        assert result == {"first": True}


# ── _validate_diagram_json tests ────────────────────────────────

class TestValidateDiagramJson:

    def test_valid_diagram(self):
        data = {
            "nodes": [
                {"id": "x", "label": "X", "type": "INDEPENDENT"},
                {"id": "y", "label": "Y", "type": "DEPENDENT"},
            ],
            "edges": [
                {"source_id": "x", "target_id": "y", "hypothesis_label": "H1"},
            ],
        }
        valid, reason = _validate_diagram_json(data)
        assert valid
        assert reason == ""

    def test_missing_nodes_field(self):
        valid, reason = _validate_diagram_json({"edges": []})
        assert not valid
        assert "nodes" in reason

    def test_missing_edges_field(self):
        valid, reason = _validate_diagram_json({"nodes": []})
        assert not valid
        assert "edges" in reason

    def test_nodes_not_a_list(self):
        valid, reason = _validate_diagram_json({"nodes": "bad", "edges": []})
        assert not valid
        assert "nodes" in reason

    def test_node_missing_id(self):
        data = {"nodes": [{"label": "X", "type": "INDEPENDENT"}], "edges": []}
        valid, reason = _validate_diagram_json(data)
        assert not valid
        assert "id" in reason

    def test_node_invalid_type(self):
        data = {"nodes": [{"id": "x", "label": "X", "type": "INVALID"}], "edges": []}
        valid, reason = _validate_diagram_json(data)
        assert not valid
        assert "type" in reason

    def test_edge_missing_fields(self):
        data = {
            "nodes": [{"id": "x", "label": "X", "type": "INDEPENDENT"}],
            "edges": [{"source_id": "x"}],
        }
        valid, reason = _validate_diagram_json(data)
        assert not valid
        assert "target_id" in reason or "hypothesis_label" in reason


# ── _is_429_error / _is_timeout tests ───────────────────────────

class TestErrorTypeDetection:

    def test_detects_429_in_message(self):
        exc = Exception("HTTP 429 Too Many Requests")
        assert _is_429_error(exc)

    def test_detects_rate_limit_wording(self):
        exc = Exception("rate limit exceeded")
        assert _is_429_error(exc)

    def test_detects_timeout_wording(self):
        exc = Exception("Request timed out after 45s")
        assert _is_timeout(exc)

    def test_extracts_retry_after_from_exception_message(self):
        exc = Exception("Provider returned error, headers={'Retry-After': '29'}")
        assert _retry_after_seconds(exc) == 29.0

    def test_does_not_false_flag_normal_error(self):
        exc = Exception("Internal server error")
        assert not _is_429_error(exc)
        assert not _is_timeout(exc)


# ── cache tests ─────────────────────────────────────────────────

class TestResponseCache:

    def test_cache_miss_returns_none(self):
        assert _cache_get([{"role": "user", "content": "hi"}], "test-model") is None

    def test_cache_hit_returns_response(self):
        messages = [{"role": "user", "content": "hello"}]
        model = "test-model"
        response = {"choices": [{"message": {"content": "hi"}}]}

        _cache_set(messages, model, response)
        cached = _cache_get(messages, model)
        assert cached is not None
        assert cached["choices"][0]["message"]["content"] == "hi"

    def test_cache_ttl_expires(self):
        messages = [{"role": "user", "content": "data"}]
        model = "ttl-test"
        response = {"data": "old"}

        _cache_set(messages, model, response)

        # Simulate TTL expiry by advancing time via patching.
        original_time = time.monotonic

        def fast_forward():
            return original_time() + 600  # 10 min later

        with patch("app.agent.orchestrator.time.monotonic", fast_forward):
            cached = _cache_get(messages, model)
            assert cached is None

    def test_cache_key_differs_by_model(self):
        msgs = [{"role": "user", "content": "same"}]
        key_a = _cache_key(msgs, "model-a")
        key_b = _cache_key(msgs, "model-b")
        assert key_a != key_b

    def test_cache_key_differs_by_messages(self):
        key_a = _cache_key([{"role": "user", "content": "a"}], "m")
        key_b = _cache_key([{"role": "user", "content": "b"}], "m")
        assert key_a != key_b


# ── call_llm with mocked litellm ────────────────────────────────

class FakeResponse(dict):
    """Simulates a ``litellm.completion()`` return value (dict-like)."""

    def __init__(self, content: str, prompt_tokens: int = 10, completion_tokens: int = 20):
        usage = MagicMock()
        usage.prompt_tokens = prompt_tokens
        usage.completion_tokens = completion_tokens
        usage.total_tokens = prompt_tokens + completion_tokens
        super().__init__({
            "choices": [{"message": {"content": content, "role": "assistant"}}],
            "usage": usage,
        })


@pytest.fixture(autouse=True)
def _clear_cache():
    """Clear the module-level response cache before each test to prevent
    test-order dependencies."""
    _response_cache.clear()


class TestCallLlm:

    def test_litellm_model_name_supports_groq(self):
        assert _litellm_model_name("groq", "openai/gpt-oss-120b") == "groq/openai/gpt-oss-120b"
        assert (
            _litellm_model_name(
                "openrouter",
                "nvidia/nemotron-3-ultra-550b-a55b:free",
            )
            == "openrouter/nvidia/nemotron-3-ultra-550b-a55b:free"
        )

    def test_successful_call(self):
        fake = FakeResponse("Hello from LLM")
        with patch("app.agent.orchestrator.litellm.completion", return_value=fake):
            response, log = call_llm(
                messages=[{"role": "user", "content": "hi"}],
            )

        assert response["choices"][0]["message"]["content"] == "Hello from LLM"
        assert log.model_used == "nvidia/nemotron-3-ultra-550b-a55b:free"
        assert log.latency_ms > 0
        assert log.token_usage["total_tokens"] == 30
        assert not log.fallback_triggered
        assert log.error_type is None

    def test_custom_model(self):
        fake = FakeResponse("ok")
        with patch("app.agent.orchestrator.litellm.completion", return_value=fake):
            response, log = call_llm(
                messages=[{"role": "user", "content": "hi"}],
                model="qwen/qwen3-coder:free",
            )

        assert log.model_used == "qwen/qwen3-coder:free"

    def test_groq_provider_uses_groq_model_prefix(self):
        fake = FakeResponse("ok")
        with patch("app.agent.orchestrator.litellm.completion", return_value=fake) as mock_completion:
            call_llm(
                messages=[{"role": "user", "content": "hi"}],
                model="openai/gpt-oss-120b",
                provider="groq",
            )

        _, kwargs = mock_completion.call_args
        assert kwargs["model"] == "groq/openai/gpt-oss-120b"

    def test_429_triggers_fallback(self):
        fake_ok = FakeResponse("fallback worked")

        def side_effect(*args, **kwargs):
            # First call raises 429, second succeeds.
            if side_effect.call_count == 0:
                side_effect.call_count += 1
                raise Exception("HTTP 429 Too Many Requests")
            return fake_ok
        side_effect.call_count = 0

        with patch("app.agent.orchestrator.litellm.completion", side_effect=side_effect):
            with patch("app.agent.orchestrator.time.sleep") as sleep:
                response, log = call_llm(
                    messages=[{"role": "user", "content": "hi"}],
                    model="nvidia/nemotron-3-ultra-550b-a55b:free",
                )

        assert response["choices"][0]["message"]["content"] == "fallback worked"
        assert log.fallback_triggered
        assert log.error_type == "429_rate_limit"
        sleep.assert_called_once_with(1)

    def test_all_fallbacks_exhausted(self):
        def always_fails(*args, **kwargs):
            raise Exception("HTTP 429 Too Many Requests")

        with patch("app.agent.orchestrator.litellm.completion", side_effect=always_fails):
            with patch("app.agent.orchestrator.time.sleep"):
                response, log = call_llm(
                    messages=[{"role": "user", "content": "hi"}],
                    model="nvidia/nemotron-3-ultra-550b-a55b:free",
                    routing=RoutingConfig(max_fallback_depth=1),
                )

        # Should return structured error response
        content = response["choices"][0]["message"]["content"]
        parsed = json.loads(content)
        assert parsed["error"] is True
        assert log.fallback_triggered
        assert log.error_type == "429_rate_limit"

    def test_explicit_groq_fallback_uses_openrouter_once(self):
        attempted_models = []

        def side_effect(*args, **kwargs):
            attempted_models.append(kwargs["model"])
            if kwargs["model"] == "groq/openai/gpt-oss-120b":
                raise Exception("HTTP 429 Too Many Requests")
            return FakeResponse("fallback worked")

        with patch("app.agent.orchestrator.litellm.completion", side_effect=side_effect):
            with patch("app.agent.orchestrator.time.sleep"):
                response, log = call_llm(
                    messages=[{"role": "user", "content": "hi"}],
                    model="openai/gpt-oss-120b",
                    provider="groq",
                    fallback_provider="openrouter",
                    fallback_model="nvidia/nemotron-3-ultra-550b-a55b:free",
                    max_attempts=1,
                )

        assert response["choices"][0]["message"]["content"] == "fallback worked"
        assert attempted_models == [
            "groq/openai/gpt-oss-120b",
            "openrouter/nvidia/nemotron-3-ultra-550b-a55b:free",
        ]
        assert log.fallback_triggered

    def test_default_fallback_chain_reaches_openrouter_free(self):
        attempted_models = []

        def side_effect(*args, **kwargs):
            attempted_models.append(kwargs["model"].removeprefix("openrouter/"))
            if kwargs["model"] == "openrouter/openrouter/free":
                return FakeResponse("openrouter free worked")
            raise Exception("HTTP 429 Too Many Requests")

        with patch("app.agent.orchestrator.litellm.completion", side_effect=side_effect):
            with patch("app.agent.orchestrator.time.sleep"):
                response, log = call_llm(
                    messages=[{"role": "user", "content": "hi"}],
                    model="nvidia/nemotron-3-ultra-550b-a55b:free",
                )

        assert response["choices"][0]["message"]["content"] == "openrouter free worked"
        assert attempted_models == [
            "nvidia/nemotron-3-ultra-550b-a55b:free",
            "meta-llama/llama-3.3-70b-instruct:free",
            "qwen/qwen3-coder:free",
            "openrouter/free",
        ]
        assert log.fallback_triggered

    def test_too_many_retries_stops(self):
        def always_fails(*args, **kwargs):
            raise Exception("timeout")

        with patch("app.agent.orchestrator.litellm.completion", side_effect=always_fails):
            with patch("app.agent.orchestrator.MAX_LLM_RETRIES", 2):
                response, log = call_llm(
                    messages=[{"role": "user", "content": "hi"}],
                    model="qwen/qwen3-coder:free",
                )

        content = response["choices"][0]["message"]["content"]
        parsed = json.loads(content)
        assert parsed["error"] is True

    def test_cache_hit_skips_api_call(self):
        messages = [{"role": "user", "content": "cached query"}]
        model = "nvidia/nemotron-3-ultra-550b-a55b:free"
        fake = FakeResponse("cached response")

        # Populate cache.
        _cache_set(messages, model, fake)

        with patch("app.agent.orchestrator.litellm.completion") as mock_completion:
            response, log = call_llm(messages=messages, model=model)
            mock_completion.assert_not_called()

        assert response["choices"][0]["message"]["content"] == "cached response"
        assert log.model_used == model

    def test_passes_tools_parameter(self):
        fake = FakeResponse("with tools")
        tools = [{"name": "test_tool", "description": "A test", "parameters": {"type": "object", "properties": {}}}]

        with patch("app.agent.orchestrator.litellm.completion", return_value=fake) as mock_completion:
            call_llm(
                messages=[{"role": "user", "content": "use tool"}],
                tools=tools,
            )

        args, kwargs = mock_completion.call_args
        assert "tools" in kwargs
        assert kwargs["tools"] == tools


# ── extract_diagram_from_response ───────────────────────────────

class TestExtractDiagramFromResponse:

    def test_extracts_valid_diagram(self):
        response = {
            "choices": [
                {
                    "message": {
                        "content": json.dumps({
                            "nodes": [
                                {"id": "x", "label": "X", "type": "INDEPENDENT"},
                            ],
                            "edges": [],
                        }),
                    }
                }
            ]
        }
        data, error = extract_diagram_from_response(response)
        assert error is None
        assert data["nodes"][0]["id"] == "x"

    def test_returns_error_for_missing_choices(self):
        data, error = extract_diagram_from_response({})
        assert data is None
        assert error is not None

    def test_returns_error_for_invalid_json(self):
        response = {
            "choices": [
                {"message": {"content": "Not JSON at all"}},
            ]
        }
        data, error = extract_diagram_from_response(response)
        assert data is None
        assert error is not None

    def test_returns_error_for_missing_nodes(self):
        response = {
            "choices": [
                {"message": {"content": '{"edges": []}'}},
            ]
        }
        data, error = extract_diagram_from_response(response)
        assert data is None
        assert error is not None
        assert "nodes" in error

    def test_returns_provider_error_without_schema_validation_noise(self):
        response = {
            "choices": [
                {
                    "message": {
                        "content": json.dumps(
                            {
                                "error": True,
                                "error_type": "timeout",
                                "detail": "LLM call failed after 3 attempts.",
                            }
                        )
                    }
                }
            ]
        }

        data, error = extract_diagram_from_response(response)

        assert data is None
        assert error == "LLM provider failed: LLM call failed after 3 attempts."

    def test_extracts_tool_call_arguments(self):
        response = {
            "choices": [
                {
                    "message": {
                        "content": None,
                        "tool_calls": [
                            {
                                "type": "function",
                                "function": {
                                    "name": "extract_path_diagram",
                                    "arguments": json.dumps(
                                        {
                                            "nodes": [
                                                {
                                                    "id": "x",
                                                    "label": "X",
                                                    "type": "INDEPENDENT",
                                                }
                                            ],
                                            "edges": [],
                                        }
                                    ),
                                },
                            }
                        ],
                    }
                }
            ]
        }

        data, error = extract_diagram_from_response(response)

        assert error is None
        assert data["nodes"][0]["id"] == "x"
