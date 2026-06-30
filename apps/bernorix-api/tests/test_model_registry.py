"""Tests for the OpenRouter model registry and routing logic.

Verifies:
  - MODEL_REGISTRY contains exactly 4 entries (no Gemma, no Nemotron-Nano)
  - select_model() routes correctly per task type
  - Fallback chains are correct and respect depth limits
  - User preference override works
  - Long context routes to Qwen3-Coder
"""

import pytest

from app.agent.models import (
    FALLBACK_CHAINS,
    MODEL_REGISTRY,
    TASK_PRIMARY_MAP,
    get_fallback_chain,
    get_model_info,
    is_online,
    is_rate_limit_prone,
)
from app.agent.router import (
    DEFAULT_ROUTING,
    RoutingConfig,
    next_fallback,
    select_model,
)


# ── MODEL_REGISTRY integrity ────────────────────────────────────

class TestModelRegistry:

    def test_registry_has_exactly_four_entries(self):
        """Must have exactly 4 models: Nemotron, Llama, Qwen, openrouter/free."""
        assert len(MODEL_REGISTRY) == 4

    def test_nemotron_ultra_present_and_primary(self):
        nemotron = MODEL_REGISTRY[0]
        assert nemotron["id"] == "nvidia/nemotron-3-ultra-550b-a55b:free"
        assert nemotron["status"] == "online_verified"
        assert "strict_json" in nemotron["best_for"]

    def test_llama_33_present_and_rate_limit_prone(self):
        llama = get_model_info("meta-llama/llama-3.3-70b-instruct:free")
        assert llama is not None
        assert llama["status"] == "rate_limit_prone"

    def test_qwen3_coder_present_and_rate_limit_prone(self):
        qwen = get_model_info("qwen/qwen3-coder:free")
        assert qwen is not None
        assert qwen["status"] == "rate_limit_prone"
        assert "long_context" in qwen["best_for"]

    def test_openrouter_free_present_and_online(self):
        fallback = get_model_info("openrouter/free")
        assert fallback is not None
        assert fallback["status"] == "online_verified"
        assert "ultimate_fallback" in fallback["best_for"]

    def test_no_gemma_in_registry(self):
        ids = [m["id"] for m in MODEL_REGISTRY]
        assert not any("gemma" in mid.lower() for mid in ids)

    def test_no_nemotron_nano_in_registry(self):
        ids = [m["id"] for m in MODEL_REGISTRY]
        assert not any("nano" in mid.lower() for mid in ids)

    def test_all_registry_ids_have_model_info(self):
        for m in MODEL_REGISTRY:
            info = get_model_info(m["id"])
            assert info is not None
            assert info["id"] == m["id"]

    def test_unknown_model_returns_none(self):
        assert get_model_info("nonexistent/model") is None


# ── is_online / is_rate_limit_prone ─────────────────────────────

class TestModelStatus:

    def test_nemotron_is_online(self):
        assert is_online("nvidia/nemotron-3-ultra-550b-a55b:free")

    def test_llama_is_rate_limit_prone(self):
        assert is_rate_limit_prone("meta-llama/llama-3.3-70b-instruct:free")

    def test_qwen_is_rate_limit_prone(self):
        assert is_rate_limit_prone("qwen/qwen3-coder:free")

    def test_openrouter_free_is_online(self):
        assert is_online("openrouter/free")

    def test_unknown_model_not_online(self):
        assert not is_online("fake/model")

    def test_unknown_model_not_rate_limit_prone(self):
        assert not is_rate_limit_prone("fake/model")


# ── TASK_PRIMARY_MAP ────────────────────────────────────────────

class TestTaskPrimaryMap:

    def test_extract_path_diagram_maps_to_nemotron(self):
        assert TASK_PRIMARY_MAP["extract_path_diagram"] == \
            "nvidia/nemotron-3-ultra-550b-a55b:free"

    def test_generate_syntax_maps_to_nemotron(self):
        assert TASK_PRIMARY_MAP["generate_syntax"] == \
            "nvidia/nemotron-3-ultra-550b-a55b:free"

    def test_export_syntax_maps_to_qwen(self):
        assert TASK_PRIMARY_MAP["export_syntax"] == "qwen/qwen3-coder:free"

    def test_chat_maps_to_llama(self):
        assert TASK_PRIMARY_MAP["chat"] == \
            "meta-llama/llama-3.3-70b-instruct:free"


# ── FALLBACK_CHAINS ─────────────────────────────────────────────

class TestFallbackChains:

    def test_nemotron_fallback_chain(self):
        chain = FALLBACK_CHAINS["nvidia/nemotron-3-ultra-550b-a55b:free"]
        assert chain == [
            "meta-llama/llama-3.3-70b-instruct:free",
            "qwen/qwen3-coder:free",
            "openrouter/free",
        ]

    def test_llama_fallback_chain(self):
        chain = FALLBACK_CHAINS["meta-llama/llama-3.3-70b-instruct:free"]
        assert chain == [
            "qwen/qwen3-coder:free",
            "openrouter/free",
        ]

    def test_qwen_fallback_chain(self):
        chain = FALLBACK_CHAINS["qwen/qwen3-coder:free"]
        assert chain == ["openrouter/free"]

    def test_openrouter_free_has_no_fallback(self):
        assert FALLBACK_CHAINS["openrouter/free"] == []

    def test_get_fallback_chain_function(self):
        chain = get_fallback_chain("nvidia/nemotron-3-ultra-550b-a55b:free")
        assert len(chain) == 3

    def test_get_fallback_chain_unknown_model(self):
        assert get_fallback_chain("fake/model") == []


# ── select_model ────────────────────────────────────────────────

class TestSelectModel:

    def test_user_preference_override(self):
        model = select_model(
            task_type="extract_path_diagram",
            user_preference="meta-llama/llama-3.3-70b-instruct:free",
        )
        assert model == "meta-llama/llama-3.3-70b-instruct:free"

    def test_user_preference_unknown_falls_through(self):
        model = select_model(
            task_type="extract_path_diagram",
            user_preference="nonexistent/model",
        )
        # Falls through to task-based → Nemotron
        assert model == "nvidia/nemotron-3-ultra-550b-a55b:free"

    def test_extract_path_diagram_uses_nemotron(self):
        model = select_model(task_type="extract_path_diagram")
        assert model == "nvidia/nemotron-3-ultra-550b-a55b:free"

    def test_generate_syntax_uses_nemotron(self):
        model = select_model(task_type="generate_syntax")
        assert model == "nvidia/nemotron-3-ultra-550b-a55b:free"

    def test_export_syntax_uses_qwen(self):
        model = select_model(task_type="export_syntax")
        assert model == "qwen/qwen3-coder:free"

    def test_chat_uses_llama(self):
        model = select_model(task_type="chat")
        assert model == "meta-llama/llama-3.3-70b-instruct:free"

    def test_unknown_task_defaults_to_nemotron(self):
        model = select_model(task_type="unknown_task")
        assert model == "nvidia/nemotron-3-ultra-550b-a55b:free"

    def test_large_context_routes_to_qwen(self):
        model = select_model(
            task_type="chat",
            context_size=250_000,
        )
        assert model == "qwen/qwen3-coder:free"

    def test_small_context_uses_task_default(self):
        model = select_model(
            task_type="chat",
            context_size=10_000,
        )
        assert model == "meta-llama/llama-3.3-70b-instruct:free"


# ── next_fallback ───────────────────────────────────────────────

class TestNextFallback:

    def test_fallback_from_nemotron_skips_tried(self):
        fallback = next_fallback(
            current_model="nvidia/nemotron-3-ultra-550b-a55b:free",
            tried=["nvidia/nemotron-3-ultra-550b-a55b:free"],
        )
        assert fallback == "meta-llama/llama-3.3-70b-instruct:free"

    def test_fallback_skips_already_tried_models(self):
        fallback = next_fallback(
            current_model="nvidia/nemotron-3-ultra-550b-a55b:free",
            tried=[
                "nvidia/nemotron-3-ultra-550b-a55b:free",
                "meta-llama/llama-3.3-70b-instruct:free",
            ],
        )
        assert fallback == "qwen/qwen3-coder:free"

    def test_default_depth_reaches_openrouter_free(self):
        fallback = next_fallback(
            current_model="qwen/qwen3-coder:free",
            tried=[
                "nvidia/nemotron-3-ultra-550b-a55b:free",
                "meta-llama/llama-3.3-70b-instruct:free",
                "qwen/qwen3-coder:free",
            ],
        )
        assert fallback == "openrouter/free"

    def test_fallback_exhaustion_returns_empty(self):
        fallback = next_fallback(
            current_model="nvidia/nemotron-3-ultra-550b-a55b:free",
            tried=[
                "nvidia/nemotron-3-ultra-550b-a55b:free",
                "meta-llama/llama-3.3-70b-instruct:free",
                "qwen/qwen3-coder:free",
                "openrouter/free",
            ],
        )
        assert fallback == ""

    def test_fallback_respects_depth_limit(self):
        routing = RoutingConfig(max_fallback_depth=1)
        fallback = next_fallback(
            current_model="nvidia/nemotron-3-ultra-550b-a55b:free",
            tried=[
                "nvidia/nemotron-3-ultra-550b-a55b:free",
                "meta-llama/llama-3.3-70b-instruct:free",
            ],
            routing=routing,
        )
        assert fallback == ""  # depth limit reached

    def test_no_fallback_for_openrouter_free(self):
        fallback = next_fallback(
            current_model="openrouter/free",
            tried=[],
        )
        assert fallback == ""

    def test_default_routing_has_retry_on_429(self):
        assert DEFAULT_ROUTING.retry_on_429 is True
        assert DEFAULT_ROUTING.max_retries_per_model == 2
        assert DEFAULT_ROUTING.max_fallback_depth == 3
