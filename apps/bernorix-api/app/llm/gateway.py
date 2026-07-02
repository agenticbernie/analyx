from __future__ import annotations

import hashlib
import json
import logging
import os
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from .exceptions import LLMConfigurationError, LLMProviderError
from .providers import get_provider
from .registry import get_model_option

logger = logging.getLogger("bernorix.llm")

LLM_REQUEST_TIMEOUT_SECONDS = int(os.getenv("LLM_REQUEST_TIMEOUT_SECONDS", "90"))
LLM_MAX_ATTEMPTS = int(os.getenv("LLM_MAX_ATTEMPTS", "1"))
LLM_BACKOFF_BASE_SECONDS = float(os.getenv("LLM_BACKOFF_BASE_SECONDS", "1"))
LLM_MAX_BACKOFF_SECONDS = float(os.getenv("LLM_MAX_BACKOFF_SECONDS", "30"))
_CACHE_TTL = 300


@dataclass
class CachedEntry:
    response: Dict[str, Any]
    expires_at: float


@dataclass
class LLMCallLog:
    provider_used: str = "openai"
    model_used: str = ""
    latency_ms: float = 0.0
    token_usage: Dict[str, int] = field(default_factory=dict)
    fallback_triggered: bool = False
    error_type: Optional[str] = None


_response_cache: Dict[str, CachedEntry] = {}


def _cache_key(messages: List[Dict[str, str]], cache_key: str) -> str:
    raw = json.dumps([messages, cache_key], sort_keys=True)
    return hashlib.sha256(raw.encode()).hexdigest()


def _cache_get(messages: List[Dict[str, str]], cache_key: str) -> Optional[Dict[str, Any]]:
    key = _cache_key(messages, cache_key)
    entry = _response_cache.get(key)
    if entry is None:
        return None
    if time.monotonic() > entry.expires_at:
        del _response_cache[key]
        return None
    return entry.response


def _cache_set(messages: List[Dict[str, str]], cache_key: str, response: Dict[str, Any]) -> None:
    key = _cache_key(messages, cache_key)
    _response_cache[key] = CachedEntry(response=response, expires_at=time.monotonic() + _CACHE_TTL)


def _is_429_error(exception: Exception) -> bool:
    msg = str(exception).lower()
    return "429" in msg or "rate limit" in msg or "too many requests" in msg


def _is_timeout(exception: Exception) -> bool:
    msg = str(exception).lower()
    return "timeout" in msg or "timed out" in msg


def _is_transient_provider_error(exception: Exception) -> bool:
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


def _retry_after_seconds(exception: Exception) -> Optional[float]:
    response = getattr(exception, "response", None)
    headers = getattr(response, "headers", None) if response is not None else None
    if headers is not None:
        retry_after = headers.get("Retry-After") or headers.get("retry-after")
        if retry_after is not None:
            try:
                return max(0.0, float(retry_after))
            except (TypeError, ValueError):
                pass
    return None


def _rate_limit_backoff_seconds(exception: Exception, attempt: int) -> float:
    retry_after = _retry_after_seconds(exception)
    if retry_after is not None:
        return min(retry_after, LLM_MAX_BACKOFF_SECONDS)
    return min(LLM_BACKOFF_BASE_SECONDS * (2 ** max(0, attempt - 1)), LLM_MAX_BACKOFF_SECONDS)


def _response_to_dict(response: Any) -> Dict[str, Any]:
    if hasattr(response, "model_dump"):
        return response.model_dump()
    if isinstance(response, dict):
        return response
    return json.loads(json.dumps(response, default=str))


def _resolve_model_and_provider(
    model: Optional[str],
    provider: Optional[str],
    model_option: Optional[str],
) -> tuple[str, str]:
    if model_option:
        resolved = get_model_option(model_option)
        return resolved["provider"], resolved["model"]
    if provider:
        normalized = provider.lower()
        if model:
            return normalized, model
        if normalized == "openai":
            return normalized, get_model_option("openai-recommended")["model"]
        if normalized in {"moonshot", "kimi"}:
            return normalized, get_model_option("kimi-k2.6")["model"]
        if normalized == "openrouter":
            return normalized, "openrouter/free"
        return normalized, get_model_option(None)["model"]
    resolved = get_model_option(None)
    return resolved["provider"], model or resolved["model"]


def call_llm(
    messages: List[Dict[str, str]],
    model: Optional[str] = None,
    tools: Optional[List[Dict[str, Any]]] = None,
    routing: Any = None,
    timeout_seconds: Optional[int] = None,
    max_attempts: Optional[int] = None,
    background: bool = False,
    provider: Optional[str] = None,
    model_option: Optional[str] = None,
    fallback_provider: Optional[str] = None,
    fallback_model: Optional[str] = None,
) -> Tuple[Dict[str, Any], LLMCallLog]:
    del routing
    resolved_provider, resolved_model = _resolve_model_and_provider(model, provider, model_option)
    resolved_timeout = timeout_seconds or LLM_REQUEST_TIMEOUT_SECONDS
    resolved_max_attempts = max(1, max_attempts or LLM_MAX_ATTEMPTS)
    current_provider = resolved_provider
    current_model = resolved_model
    current_cache_key = f"{current_provider}:{current_model}"
    log = LLMCallLog(provider_used=current_provider, model_used=current_model)

    cached = _cache_get(messages, current_cache_key)
    if cached is not None:
        return cached, log

    provider_client = get_provider(current_provider)
    explicit_fallback_enabled = bool(fallback_provider and fallback_model)
    total_attempts = 0
    tried: list[str] = []
    max_total_attempts = resolved_max_attempts + (1 if explicit_fallback_enabled else 0)

    while total_attempts < max_total_attempts:
        total_attempts += 1
        tried.append(f"{current_provider}:{current_model}")
        log.provider_used = current_provider
        log.model_used = current_model
        t0 = time.perf_counter()
        try:
            provider_response = provider_client.complete(
                model=current_model,
                messages=messages,
                tools=tools,
                timeout_seconds=resolved_timeout,
            )
            response = provider_response.response
            latency = (time.perf_counter() - t0) * 1000.0
            log.latency_ms = latency
            usage = response.get("usage") or {}
            if usage:
                if isinstance(usage, dict):
                    log.token_usage = {
                        "prompt_tokens": usage.get("prompt_tokens", 0) or 0,
                        "completion_tokens": usage.get("completion_tokens", 0) or 0,
                        "total_tokens": usage.get("total_tokens", 0) or 0,
                    }
                else:
                    log.token_usage = {
                        "prompt_tokens": getattr(usage, "prompt_tokens", 0) or 0,
                        "completion_tokens": getattr(usage, "completion_tokens", 0) or 0,
                        "total_tokens": getattr(usage, "total_tokens", 0) or 0,
                    }
            _cache_set(messages, current_cache_key, response)
            logger.info(
                "LLM call succeeded provider=%s model=%s timeout=%ss max_attempts=%d latency=%.1fms tokens=%s",
                current_provider,
                current_model,
                resolved_timeout,
                resolved_max_attempts,
                latency,
                log.token_usage,
            )
            return response, log
        except Exception as exc:
            latency = (time.perf_counter() - t0) * 1000.0
            if _is_429_error(exc):
                log.error_type = "429_rate_limit"
            elif _is_timeout(exc):
                log.error_type = "timeout"
            else:
                log.error_type = type(exc).__name__
            logger.warning(
                "LLM call failed provider=%s model=%s error=%s latency=%.1fms",
                current_provider,
                current_model,
                exc,
                latency,
            )

            next_provider = current_provider
            next_model = ""
            if explicit_fallback_enabled and _is_transient_provider_error(exc):
                next_provider = fallback_provider or current_provider
                next_model = fallback_model or ""
                explicit_fallback_enabled = False
            if not next_model:
                logger.error("All fallbacks exhausted after %d attempts tried=%s", total_attempts, tried)
                error_response = {
                    "choices": [
                        {
                            "message": {
                                "role": "assistant",
                                "content": json.dumps(
                                    {
                                        "error": True,
                                        "error_type": log.error_type or "unknown",
                                        "detail": (
                                            f"LLM call failed after {total_attempts} attempts. "
                                            f"Last error on {current_model}: {exc}"
                                        ),
                                    }
                                ),
                            }
                        }
                    ],
                    "usage": None,
                }
                log.fallback_triggered = True
                return error_response, log

            log.fallback_triggered = True
            if _is_429_error(exc):
                backoff_seconds = _rate_limit_backoff_seconds(exc, total_attempts) if background else 0.0
                if backoff_seconds > 0:
                    time.sleep(backoff_seconds)

            current_provider = next_provider
            current_model = next_model
            current_cache_key = f"{current_provider}:{current_model}"
            provider_client = get_provider(current_provider)
            logger.info("Falling back to provider=%s model=%s", current_provider, current_model)

    return {
        "choices": [
            {
                "message": {
                    "role": "assistant",
                    "content": json.dumps(
                        {
                            "error": True,
                            "error_type": "max_retries_exceeded",
                            "detail": f"Exceeded max retries ({resolved_max_attempts})",
                        }
                    ),
                }
            }
        ],
        "usage": None,
    }, log
