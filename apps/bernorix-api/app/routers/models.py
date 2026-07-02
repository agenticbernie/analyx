"""Model listing and recommendation endpoints.

Returns the enriched model registry for the frontend Model Selector,
and provides task-based recommendation queries.
"""

from typing import List, Optional

from fastapi import APIRouter, Query

from app.agent.models import MODEL_REGISTRY as RAW_REGISTRY, TASK_PRIMARY_MAP
from app.llm.registry import list_model_options

router = APIRouter(prefix="/api/v1", tags=["models"])

# ── Enriched registry with display metadata ─────────────────────

MODEL_DISPLAY: List[dict] = [
    {
        "id": "nvidia/nemotron-3-ultra-550b-a55b:free",
        "provider": "nvidia",
        "name": "Nemotron Ultra",
        "status": "online_verified",
        "best_for": "strict_json, complex_reasoning",
        "notes": "Top-tier reasoning with perfect JSON output",
        "context_length": 1_000_000,
        "tier": "power",
        "tag": "Best for reasoning",
    },
    {
        "id": "meta-llama/llama-3.3-70b-instruct:free",
        "provider": "meta",
        "name": "Llama 3.3 70B",
        "status": "rate_limit_prone",
        "best_for": "tool_calling",
        "notes": "High-quality reasoning, but frequently hits OpenRouter 429",
        "context_length": 128_000,
        "tier": "power",
        "tag": "Best for reasoning",
    },
    {
        "id": "qwen/qwen3-coder:free",
        "provider": "qwen",
        "name": "Qwen3 Coder",
        "status": "rate_limit_prone",
        "best_for": "code_generation, long_context",
        "notes": "128k context window, good for large RAG payloads",
        "context_length": 128_000,
        "tier": "power",
        "tag": "Best for reasoning",
    },
    {
        "id": "openrouter/free",
        "provider": "openrouter",
        "name": "OpenRouter Free Router",
        "status": "online_verified",
        "best_for": "ultimate_fallback",
        "notes": "Auto-routes to any available free model when all others fail",
        "context_length": None,
        "tier": "safety_net",
        "tag": "Fallback only",
    },
]

_MODEL_BY_ID: dict[str, dict] = {m["id"]: m for m in MODEL_DISPLAY}


@router.get("/models")
async def list_models() -> List[dict]:
    """Return the full enriched model registry with display metadata."""
    return MODEL_DISPLAY


@router.get("/models/recommend")
async def recommend_model(task_type: str = Query("chat")) -> dict:
    """Return the recommended model for a given task type."""
    model_id = TASK_PRIMARY_MAP.get(
        task_type,
        "nvidia/nemotron-3-ultra-550b-a55b:free",
    )
    result = _MODEL_BY_ID.get(model_id)
    if result is None:
        result = MODEL_DISPLAY[0]
    return result


@router.get("/models/options")
async def list_model_options_endpoint() -> List[dict]:
    return list_model_options()
