"""Orchestrator that wires user input, RAG context, tools, and the
system prompt into a payload and calls provider-backed LLMs via LiteLLM.

Key design decisions:
  - ``litellm.completion()`` instead of raw HTTP (handles retries,
    streaming, provider-specific quirks).
  - Smart fallback chain: if the primary model 429s or times out,
    the next model in the chain is tried automatically.
  - Responses are cached (TTL 5 min) to avoid redundant API calls.
  - JSON extraction uses regex before ``json.loads()`` to handle
    models that prepend/append explanatory text.
"""

import hashlib
import json
import logging
import os
import re
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

import litellm

from .prompts import build_agent_prompt
from .router import DEFAULT_ROUTING, RoutingConfig, next_fallback, select_model
from .tools import ALL_TOOLS

# ── logging ─────────────────────────────────────────────────────

logger = logging.getLogger("bernorix.orchestrator")

# ── env defaults ────────────────────────────────────────────────

OPENROUTER_API_KEY: Optional[str] = os.getenv("OPENROUTER_API_KEY")
GROQ_API_KEY: Optional[str] = os.getenv("GROQ_API_KEY")
GROQ_METHOD_ROUTER_MODEL: str = os.getenv(
    "GROQ_METHOD_ROUTER_MODEL",
    "llama-3.3-70b-versatile",
)
DEFAULT_MODEL: str = os.getenv(
    "DEFAULT_MODEL",
    "nvidia/nemotron-3-ultra-550b-a55b:free",
)
LLM_TIMEOUT_SECONDS: int = int(os.getenv("LLM_TIMEOUT_SECONDS", "45"))
LLM_INTERACTIVE_TIMEOUT_SECONDS: int = int(
    os.getenv("LLM_INTERACTIVE_TIMEOUT_SECONDS", str(LLM_TIMEOUT_SECONDS))
)
LLM_BACKGROUND_TIMEOUT_SECONDS: int = int(
    os.getenv("LLM_BACKGROUND_TIMEOUT_SECONDS", "240")
)
MAX_LLM_RETRIES: int = int(os.getenv("MAX_LLM_RETRIES", "3"))
LLM_BACKOFF_BASE_SECONDS: float = float(
    os.getenv("LLM_BACKOFF_BASE_SECONDS", "1")
)
LLM_MAX_BACKOFF_SECONDS: float = float(
    os.getenv("LLM_MAX_BACKOFF_SECONDS", "30")
)

# OpenRouter-specific headers (required by OpenRouter ToS)
_OPENROUTER_HEADERS = {
    "HTTP-Referer": os.getenv("OPENROUTER_REFERER", "https://bernorix.ai"),
    "X-Title": os.getenv("OPENROUTER_APP_TITLE", "Bernorix Agent"),
}
_OPENROUTER_API_BASE = "https://openrouter.ai/api/v1"
_GROQ_API_BASE = "https://api.groq.com/openai/v1"

# Keep OpenRouter globals for backward compatibility. Provider-specific
# requests pass explicit kwargs at call time.
litellm.api_base = _OPENROUTER_API_BASE
litellm.api_key = OPENROUTER_API_KEY or ""
litellm.drop_params = True  # silently drop unsupported params per model

# ── cache ───────────────────────────────────────────────────────

_CACHE_TTL = 300  # 5 minutes


@dataclass
class CachedEntry:
    response: Dict[str, Any]
    expires_at: float


_response_cache: Dict[str, CachedEntry] = {}


def _cache_key(messages: List[Dict[str, str]], model: str) -> str:
    raw = json.dumps([messages, model], sort_keys=True)
    return hashlib.sha256(raw.encode()).hexdigest()


def _cache_get(messages: List[Dict[str, str]], model: str) -> Optional[Dict[str, Any]]:
    key = _cache_key(messages, model)
    entry = _response_cache.get(key)
    if entry is None:
        return None
    if time.monotonic() > entry.expires_at:
        del _response_cache[key]
        return None
    logger.debug("Cache hit for model=%s", model)
    return entry.response


def _cache_set(messages: List[Dict[str, str]], model: str, response: Dict[str, Any]) -> None:
    key = _cache_key(messages, model)
    _response_cache[key] = CachedEntry(
        response=response,
        expires_at=time.monotonic() + _CACHE_TTL,
    )


# ── response parsing ────────────────────────────────────────────

def _find_first_json(text: str) -> Optional[str]:
    """Extract the first balanced JSON object from *text*.

    Uses a brace-depth counter so nested JSON objects are handled
    correctly.  Returns the raw JSON string (including braces) or
    ``None`` if no balanced object is found.
    """
    start = text.find("{")
    if start == -1:
        return None
    depth = 0
    for i in range(start, len(text)):
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
            if depth == 0:
                return text[start : i + 1]
    return None


_JSON_PATTERN = re.compile(r"\{.*\}", re.DOTALL)

# Expected fields for path-diagram extraction
_EXPECTED_DIAGRAM_FIELDS = {"nodes", "edges"}


def _extract_json(text: str) -> Optional[Dict[str, Any]]:
    """Extract the first JSON object from *text* using a brace-depth counter.

    Handles models that wrap JSON in markdown code blocks, add
    conversational prose before/after, or include multiple JSON
    objects — only the first balanced ``{...}`` is returned.
    """
    raw = _find_first_json(text)
    if raw is None:
        return None
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return None


def _parse_json_payload(value: Any) -> Optional[Dict[str, Any]]:
    """Parse a JSON object from a dict or string payload."""
    if isinstance(value, dict):
        return value
    if isinstance(value, str):
        return _extract_json(value)
    return None


def _extract_diagram_candidate(message: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Extract a candidate diagram object from content or tool-call args."""
    for tool_call in message.get("tool_calls") or []:
        function = tool_call.get("function") or {}
        if function.get("name") not in (None, "extract_path_diagram"):
            continue
        data = _parse_json_payload(function.get("arguments"))
        if data is not None:
            return data

    return _parse_json_payload(message.get("content"))


def _validate_diagram_json(data: Dict[str, Any]) -> Tuple[bool, str]:
    """Validate that *data* contains the expected path-diagram fields.

    Returns (True, "") on success, (False, reason) on failure.
    """
    missing = _EXPECTED_DIAGRAM_FIELDS - set(data.keys())
    if missing:
        return False, f"Missing fields: {missing}"
    if not isinstance(data.get("nodes"), list):
        return False, "'nodes' must be a list"
    if not isinstance(data.get("edges"), list):
        return False, "'edges' must be a list"
    for node in data["nodes"]:
        for field in ("id", "label", "type"):
            if field not in node:
                return False, f"Node missing field '{field}'"
        if node.get("type") not in ("INDEPENDENT", "MEDIATOR", "DEPENDENT", "CONTROL"):
            return False, f"Invalid node type: {node.get('type')}"
    for edge in data["edges"]:
        for field in ("source_id", "target_id", "hypothesis_label"):
            if field not in edge:
                return False, f"Edge missing field '{field}'"
    return True, ""


# ── LLM call with fallback ──────────────────────────────────────

def _is_429_error(exception: Exception) -> bool:
    msg = str(exception).lower()
    return "429" in msg or "rate limit" in msg or "too many requests" in msg


def _is_timeout(exception: Exception) -> bool:
    msg = str(exception).lower()
    return "timeout" in msg or "timed out" in msg


_RETRY_AFTER_PATTERN = re.compile(
    r"['\"]?retry-after['\"]?\s*[:=]\s*['\"]?(\d+(?:\.\d+)?)",
    re.IGNORECASE,
)


def _header_value(headers: Any, name: str) -> Optional[str]:
    """Read a header value from dict-like or object-like headers."""
    if not headers:
        return None
    if hasattr(headers, "get"):
        return (
            headers.get(name)
            or headers.get(name.lower())
            or headers.get(name.title())
        )
    return None


def _retry_after_seconds(exception: Exception) -> Optional[float]:
    """Extract Retry-After seconds from LiteLLM/OpenRouter exceptions."""
    response = getattr(exception, "response", None)
    retry_after = _header_value(getattr(response, "headers", None), "Retry-After")
    retry_after = retry_after or _header_value(
        getattr(exception, "headers", None),
        "Retry-After",
    )

    if retry_after is not None:
        try:
            return max(0.0, float(retry_after))
        except (TypeError, ValueError):
            pass

    match = _RETRY_AFTER_PATTERN.search(str(exception))
    if match:
        return max(0.0, float(match.group(1)))
    return None


def _rate_limit_backoff_seconds(exception: Exception, attempt: int) -> float:
    """Return bounded backoff for a rate-limited attempt."""
    retry_after = _retry_after_seconds(exception)
    if retry_after is not None:
        return min(retry_after, LLM_MAX_BACKOFF_SECONDS)
    if LLM_BACKOFF_BASE_SECONDS <= 0:
        return 0.0
    return min(
        LLM_BACKOFF_BASE_SECONDS * (2 ** max(0, attempt - 1)),
        LLM_MAX_BACKOFF_SECONDS,
    )


@dataclass
class LLMCallLog:
    provider_used: str = "openrouter"
    model_used: str = ""
    latency_ms: float = 0.0
    token_usage: Dict[str, int] = field(default_factory=dict)
    fallback_triggered: bool = False
    error_type: Optional[str] = None


def _litellm_model_name(provider: str, model: str) -> str:
    provider = (provider or "openrouter").lower()
    if provider == "groq":
        return f"groq/{model}"
    if provider == "openrouter":
        return f"openrouter/{model}"
    return model


def _resolve_model(provider: str, model: Optional[str]) -> str:
    if model:
        return model
    if (provider or "openrouter").lower() == "groq":
        return GROQ_METHOD_ROUTER_MODEL
    return DEFAULT_MODEL


def _provider_request_kwargs(provider: str) -> Dict[str, Any]:
    provider = (provider or "openrouter").lower()
    if provider == "groq":
        return {
            "api_base": _GROQ_API_BASE,
            "api_key": GROQ_API_KEY or "",
        }
    if provider == "openrouter":
        return {
            "api_base": _OPENROUTER_API_BASE,
            "api_key": OPENROUTER_API_KEY or "",
            "extra_headers": _OPENROUTER_HEADERS,
        }
    return {}


def _is_provider_transient_error(exception: Exception) -> bool:
    msg = str(exception).lower()
    if _is_429_error(exception) or _is_timeout(exception):
        return True
    return any(
        marker in msg
        for marker in (
            "500",
            "502",
            "503",
            "504",
            "internal server error",
            "bad gateway",
            "service unavailable",
            "provider error",
            "invalid response",
            "malformed",
            "json decode",
        )
    )


def call_llm(
    messages: List[Dict[str, str]],
    model: Optional[str] = None,
    tools: Optional[List[Dict[str, Any]]] = None,
    routing: RoutingConfig = DEFAULT_ROUTING,
    timeout_seconds: Optional[int] = None,
    max_attempts: Optional[int] = None,
    background: bool = False,
    provider: Optional[str] = None,
    fallback_provider: Optional[str] = None,
    fallback_model: Optional[str] = None,
) -> Tuple[Dict[str, Any], LLMCallLog]:
    """Call the LLM via LiteLLM with automatic fallback on failure.

    Args:
        messages: Conversation messages (system + user + assistant).
        model: Model ID override.  If None, uses ``DEFAULT_MODEL``.
        tools: Function-calling tool definitions.
        routing: Strategy configuration (retry, fallback depth, etc.).
        provider: Primary LiteLLM provider name (for example ``groq`` or
            ``openrouter``). Defaults to ``openrouter``.
        fallback_provider: Optional provider to try once after a transient
            failure on the primary provider.
        fallback_model: Optional model ID for the explicit fallback.

    Returns:
        A tuple of ``(response_dict, log_entry)`` where ``response_dict``
        is the raw ``litellm.completion()`` result, and ``log_entry``
        contains the metadata for monitoring.
    """
    current_provider = (provider or "openrouter").lower()
    _model = _resolve_model(current_provider, model)
    log = LLMCallLog()
    log.provider_used = current_provider

    # Check cache first.
    cache_model = _litellm_model_name(current_provider, _model)
    cached = _cache_get(messages, cache_model)
    if cached is None and cache_model != _model:
        cached = _cache_get(messages, _model)
    if cached is not None:
        log.provider_used = current_provider
        log.model_used = _model
        return cached, log

    tried: List[str] = []
    current_model = _model
    total_attempts = 0
    resolved_timeout = (
        timeout_seconds
        if timeout_seconds is not None
        else LLM_BACKGROUND_TIMEOUT_SECONDS
        if background
        else LLM_INTERACTIVE_TIMEOUT_SECONDS
    )
    resolved_max_attempts = (
        max_attempts
        if max_attempts is not None
        else max(MAX_LLM_RETRIES, routing.max_fallback_depth + 1)
    )
    resolved_max_attempts = max(1, resolved_max_attempts)
    use_rate_limit_sleep = background or (
        timeout_seconds is None and max_attempts is None
    )
    explicit_fallback_provider = (
        (fallback_provider or "openrouter").lower()
        if fallback_model
        else None
    )
    explicit_fallback_consumed = False
    max_total_attempts = resolved_max_attempts + (1 if explicit_fallback_provider else 0)

    while total_attempts < max_total_attempts:
        total_attempts += 1
        tried.append(current_model)
        log.model_used = current_model
        log.provider_used = current_provider

        t0 = time.perf_counter()
        try:
            kwargs: Dict[str, Any] = {
                "model": _litellm_model_name(current_provider, current_model),
                "messages": messages,
                "timeout": resolved_timeout,
                "temperature": 0.1,
            }
            kwargs.update(_provider_request_kwargs(current_provider))
            if tools:
                kwargs["tools"] = tools

            response = litellm.completion(**kwargs)
            latency = (time.perf_counter() - t0) * 1000.0
            log.latency_ms = latency

            # Record token usage.
            usage = getattr(response, "usage", None) or response.get("usage")
            if usage:
                log.token_usage = {
                    "prompt_tokens": usage.prompt_tokens or 0,
                    "completion_tokens": usage.completion_tokens or 0,
                    "total_tokens": usage.total_tokens or 0,
                }

            # Cache and return on success.
            _cache_set(messages, kwargs["model"], response)
            logger.info(
                "LLM call succeeded provider=%s model=%s timeout=%ss max_attempts=%d latency=%.1fms tokens=%s",
                current_provider,
                current_model,
                resolved_timeout,
                resolved_max_attempts,
                latency,
                log.token_usage,
            )
            return (response, log)

        except Exception as exc:
            latency = (time.perf_counter() - t0) * 1000.0

            if _is_429_error(exc):
                log.error_type = "429_rate_limit"
                logger.warning(
                    "429 on provider=%s model=%s (attempt %d/%d, %.1fms)",
                    current_provider,
                    current_model,
                    total_attempts,
                    max_total_attempts,
                    latency,
                )
            elif _is_timeout(exc):
                log.error_type = "timeout"
                logger.warning(
                    "Timeout on provider=%s model=%s (attempt %d/%d, %.1fms)",
                    current_provider,
                    current_model,
                    total_attempts,
                    max_total_attempts,
                    latency,
                )
            else:
                log.error_type = type(exc).__name__
                logger.error(
                    "LLM error on provider=%s model=%s: %s (attempt %d/%d)",
                    current_provider,
                    current_model,
                    exc,
                    total_attempts,
                    max_total_attempts,
                )

            next_provider = current_provider
            next_model = ""
            if (
                explicit_fallback_provider
                and not explicit_fallback_consumed
                and _is_provider_transient_error(exc)
            ):
                next_provider = explicit_fallback_provider
                next_model = fallback_model or ""
                explicit_fallback_consumed = True
            elif current_provider != "openrouter":
                next_model = ""
            else:
                next_model = (
                    ""
                    if _is_429_error(exc) and not routing.retry_on_429
                    else next_fallback(current_model, tried, routing)
                )
            if not next_model:
                logger.error(
                    "All fallbacks exhausted after %d attempts",
                    total_attempts,
                )
                # Return a structured error response.
                error_response = {
                    "choices": [
                        {
                            "message": {
                                "role": "assistant",
                                "content": json.dumps({
                                    "error": True,
                                    "error_type": log.error_type or "unknown",
                                    "detail": (
                                        f"LLM call failed after {total_attempts} "
                                        f"attempts. Last error on {current_model}: {exc}"
                                    ),
                                }),
                            }
                        }
                    ],
                    "usage": None,
                }
                log.fallback_triggered = True
                return (error_response, log)

            log.fallback_triggered = True
            if _is_429_error(exc):
                backoff_seconds = (
                    _rate_limit_backoff_seconds(exc, total_attempts)
                    if use_rate_limit_sleep
                    else 0.0
                )
                if backoff_seconds > 0:
                    logger.info(
                        "Waiting %.1fs before fallback to provider=%s model=%s after 429",
                        backoff_seconds,
                        next_provider,
                        next_model,
                    )
                    time.sleep(backoff_seconds)
            current_provider = next_provider
            current_model = next_model
            logger.info(
                "Falling back to provider=%s model=%s (tried: %s)",
                current_provider,
                current_model,
                tried,
            )

    # Shouldn't reach here, but be safe.
    return (
        {
            "choices": [
                {
                    "message": {
                        "role": "assistant",
                        "content": json.dumps({
                            "error": True,
                            "error_type": "max_retries_exceeded",
                            "detail": f"Exceeded max retries ({resolved_max_attempts})",
                        }),
                    }
                }
            ],
            "usage": None,
        },
        log,
    )


# ── convenience: extract + validate path diagram JSON ───────────

def extract_diagram_from_response(
    response: Dict[str, Any],
) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    """Extract and validate a path-diagram JSON from an LLM response.

    Args:
        response: The raw ``litellm.completion()`` result.

    Returns:
        ``(parsed_json, error_message)``.  On success ``error_message``
        is ``None`` and ``parsed_json`` is the validated diagram dict.
        On failure ``parsed_json`` is ``None``.
    """
    try:
        message = response["choices"][0]["message"]
    except (KeyError, IndexError, TypeError):
        return None, "Unexpected response structure from LLM"

    data = _extract_diagram_candidate(message)
    if data is None:
        return None, "No valid JSON found in LLM response"

    if data.get("error") is True:
        detail = data.get("detail") or data.get("error_type") or "unknown LLM provider error"
        return None, f"LLM provider failed: {detail}"

    valid, reason = _validate_diagram_json(data)
    if not valid:
        return None, f"Diagram validation failed: {reason}"

    return data, None


# ── original Orchestrator (preserved interface) ─────────────────

class Orchestrator:
    """Prepares structured payloads for LLM inference and manages
    conversation history.

    This class keeps the original interface (``prepare_analysis_payload``,
    ``record_tool_call``, ``should_retry``) for backward compatibility
    while delegating the actual LLM call to ``call_llm()``.
    """

    def __init__(
        self,
        system_prompt: Optional[str] = None,
        tools: Optional[List[Dict[str, Any]]] = None,
        max_retries: int = 2,
    ) -> None:
        self.system_prompt = system_prompt
        self.tools = tools or ALL_TOOLS
        self.max_retries = max_retries
        self._conversation_history: List[Dict[str, str]] = []

    def prepare_analysis_payload(
        self,
        user_query: str,
        rag_context: str = "",
    ) -> Dict[str, Any]:
        """Build a payload for an LLM chat-completion API.

        Args:
            user_query: The user's research question or instruction.
            rag_context: Formatted context from ``format_context()``.

        Returns:
            A dict with keys ``messages`` and ``tools`` suitable for
            passing directly to ``call_llm()``.
        """
        prompt = build_agent_prompt(
            rag_context=rag_context,
            user_query=user_query,
        )

        self._conversation_history.append({"role": "user", "content": user_query})

        messages = [
            {"role": "system", "content": prompt},
            *self._conversation_history,
        ]

        return {
            "messages": messages,
            "tools": self.tools,
        }

    def record_tool_call(
        self,
        tool_name: str,
        arguments: Dict[str, Any],
        result: Dict[str, Any],
    ) -> None:
        """Record a tool call and its result into the conversation history.

        This enables follow-up turns where the LLM can see prior tool
        outputs (e.g., error messages for retry).
        """
        self._conversation_history.append(
            {
                "role": "assistant",
                "content": None,
                "tool_calls": [
                    {
                        "type": "function",
                        "function": {
                            "name": tool_name,
                            "arguments": arguments,
                        },
                    }
                ],
            }
        )
        self._conversation_history.append(
            {
                "role": "tool",
                "tool_call_id": tool_name,
                "content": str(result),
            }
        )

    def should_retry(self) -> bool:
        """Check whether the last tool result warrants a retry.

        Returns True if the last recorded tool result contains an error
        and we have retries remaining.
        """
        if not self._conversation_history:
            return False
        last = self._conversation_history[-1]
        if last.get("role") != "tool":
            return False
        result_str = str(last.get("content", ""))
        has_error = (
            '"status": "error"' in result_str
            or "error" in result_str.lower()
        )
        retry_count = sum(
            1
            for m in self._conversation_history
            if m.get("role") == "tool"
        )
        return has_error and retry_count <= self.max_retries

    def reset_conversation(self) -> None:
        """Clear conversation history for a fresh session."""
        self._conversation_history.clear()

    @property
    def conversation_history(self) -> List[Dict[str, str]]:
        return list(self._conversation_history)


# Module-level singleton for convenience.
orchestrator = Orchestrator()

# Compatibility re-exports for the new provider-neutral gateway.
from app.llm.gateway import (  # noqa: E402
    LLMCallLog,
    _cache_get,
    _cache_key,
    _cache_set,
    _is_429_error,
    _is_timeout,
    _response_cache,
    _retry_after_seconds,
    call_llm,
)
