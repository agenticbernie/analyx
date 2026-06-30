"""Routing logic for OpenRouter model selection.

Provides:
  - ``select_model`` — picks the right model for a given task + context
  - ``RoutingConfig`` — flags for retry-on-429 and fallback behaviour
"""

from dataclasses import dataclass, field
from typing import List

from .models import (
    FALLBACK_CHAINS,
    TASK_PRIMARY_MAP,
    get_fallback_chain,
    get_model_info,
)


# ── Configuration ───────────────────────────────────────────────

@dataclass
class RoutingConfig:
    """Strategy flags that control model selection and error handling."""

    retry_on_429: bool = True
    """When True, automatically retry with the next fallback model on 429."""

    max_retries_per_model: int = 2
    """How many times to retry the same model before falling back."""

    max_fallback_depth: int = 3
    """How many fallback models to try before giving up."""


DEFAULT_ROUTING = RoutingConfig()


# ── Public API ──────────────────────────────────────────────────

def select_model(
    task_type: str,
    user_preference: str = "auto",
    context_size: int = 0,
    routing: RoutingConfig = DEFAULT_ROUTING,
) -> str:
    """Pick the best OpenRouter model for *task_type*.

    Args:
        task_type: One of the keys in ``TASK_PRIMARY_MAP``
            (e.g. ``extract_path_diagram``, ``generate_syntax``).
        user_preference: Exact model ID to force (e.g.
            ``meta-llama/llama-3.3-70b-instruct:free``).
            ``"auto"`` (default) lets the router decide.
        context_size: Approximate token count of the input context.
            Used to route long-context requests to Qwen3-Coder.
        routing: Strategy configuration flags.

    Returns:
        An OpenRouter model ID string.
    """
    # 1. User override
    if user_preference != "auto":
        info = get_model_info(user_preference)
        if info is not None:
            return user_preference
        # Unknown preference — fall through to auto-selection

    # 2. Long context → Qwen3-Coder (128k window)
    if context_size > 200_000:
        return "qwen/qwen3-coder:free"

    # 3. Task-based routing
    primary = TASK_PRIMARY_MAP.get(task_type)
    if primary is not None:
        return primary

    # 4. Default: fastest verified model
    return "nvidia/nemotron-3-ultra-550b-a55b:free"


def next_fallback(
    current_model: str,
    tried: List[str],
    routing: RoutingConfig = DEFAULT_ROUTING,
) -> str:
    """Return the next untried fallback for *current_model*.

    Args:
        current_model: The model ID that just failed.
        tried: List of model IDs already attempted in this chain.
        routing: Strategy configuration.

    Returns:
        The next model ID to try, or an empty string if no fallback
        remains within the configured depth limit.
    """
    chain = get_fallback_chain(current_model)
    fallbacks_tried = max(0, len(tried) - 1)
    for candidate in chain:
        if candidate not in tried:
            if fallbacks_tried < routing.max_fallback_depth:
                return candidate
    return ""
