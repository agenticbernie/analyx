"""Model Registry — real-world tested OpenRouter free-tier models.

Based on live test results (June 2026):

  ✅ Nemotron Ultra (550B)  — Perfect strict JSON for variable extraction
  ⚠️ Llama-3.3-70B           — High quality but prone to 429 Rate Limits
  ⚠️ Qwen3-Coder             — Good for code, also rate-limit prone
  ✅ openrouter/free          — Ultimate safety net (random free model)

❌ Removed: Gemma-4 (failed JSON parsing), Nemotron-Nano (failed JSON parsing).
"""

from typing import Dict, List, Optional


# ── Model Registry ───────────────────────────────────────────────

ModelEntry = Dict[str, str]


MODEL_REGISTRY: List[ModelEntry] = [
    {
        "id": "nvidia/nemotron-3-ultra-550b-a55b:free",
        "provider": "nvidia",
        "status": "online_verified",
        "best_for": "strict_json, complex_reasoning",
        "notes": "Only model that returns perfect strict JSON for variable extraction",
    },
    {
        "id": "meta-llama/llama-3.3-70b-instruct:free",
        "provider": "meta",
        "status": "rate_limit_prone",
        "best_for": "tool_calling",
        "notes": "High-quality reasoning, but frequently hits OpenRouter 429",
    },
    {
        "id": "qwen/qwen3-coder:free",
        "provider": "qwen",
        "status": "rate_limit_prone",
        "best_for": "code_generation, long_context",
        "notes": "128k context window, good for large RAG payloads",
    },
    {
        "id": "openrouter/free",
        "provider": "openrouter",
        "status": "online_verified",
        "best_for": "ultimate_fallback",
        "notes": "Auto-routes to any available free model when all others fail",
    },
]


_MODEL_MAP: Dict[str, ModelEntry] = {m["id"]: m for m in MODEL_REGISTRY}
_ONLINE_IDS: List[str] = [
    m["id"] for m in MODEL_REGISTRY if m["status"] == "online_verified"
]
_RATE_LIMIT_IDS: List[str] = [
    m["id"] for m in MODEL_REGISTRY if m["status"] == "rate_limit_prone"
]


# ── Task → Primary model mapping ────────────────────────────────

TASK_PRIMARY_MAP: Dict[str, str] = {
    "extract_path_diagram": "nvidia/nemotron-3-ultra-550b-a55b:free",
    "generate_syntax": "nvidia/nemotron-3-ultra-550b-a55b:free",
    "run_analysis": "nvidia/nemotron-3-ultra-550b-a55b:free",
    "export_syntax": "qwen/qwen3-coder:free",
    "chat": "meta-llama/llama-3.3-70b-instruct:free",
}

# ── Fallback chains ─────────────────────────────────────────────

FALLBACK_CHAINS: Dict[str, List[str]] = {
    "nvidia/nemotron-3-ultra-550b-a55b:free": [
        "meta-llama/llama-3.3-70b-instruct:free",
        "qwen/qwen3-coder:free",
        "openrouter/free",
    ],
    "meta-llama/llama-3.3-70b-instruct:free": [
        "qwen/qwen3-coder:free",
        "openrouter/free",
    ],
    "qwen/qwen3-coder:free": [
        "openrouter/free",
    ],
    "openrouter/free": [],
}


def get_model_info(model_id: str) -> Optional[ModelEntry]:
    """Return the registry entry for *model_id*, or ``None``."""
    return _MODEL_MAP.get(model_id)


def is_online(model_id: str) -> bool:
    """Check whether a model is currently marked as online/verified."""
    return model_id in _ONLINE_IDS


def is_rate_limit_prone(model_id: str) -> bool:
    """Check whether a model is known to hit 429 errors."""
    return model_id in _RATE_LIMIT_IDS


def get_fallback_chain(primary_model: str) -> List[str]:
    """Return the ordered fallback chain for *primary_model*.

    Returns an empty list if the model is not in the registry.
    """
    return FALLBACK_CHAINS.get(primary_model, [])
