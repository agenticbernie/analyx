import os
from typing import Any

MODEL_OPTIONS: dict[str, dict[str, Any]] = {
    "openai-recommended": {
        "label": "OpenAI — Recommended",
        "provider": "openai",
        "model_env": "OPENAI_DEFAULT_MODEL",
        "default_model": "gpt-5.5",
        "recommended_for": ["general", "extract_diagram", "report_checking"],
    },
    "kimi-k2.6": {
        "label": "Kimi K2.6 — Long Context",
        "provider": "moonshot",
        "model_env": "KIMI_DEFAULT_MODEL",
        "default_model": "kimi-k2.6",
        "recommended_for": ["long_context", "literature_review", "deep_extraction"],
    },
}


def _env_default_model_option() -> str:
    value = os.getenv("LLM_DEFAULT_MODEL", "openai-recommended").strip().lower()
    return value if value in MODEL_OPTIONS else "openai-recommended"


def get_model_option(value: str | None) -> dict[str, Any]:
    resolved = (value or _env_default_model_option()).strip().lower()
    option = MODEL_OPTIONS.get(resolved)
    if option is None:
        raise KeyError(f"Unknown model option: {value}")
    model = os.getenv(option["model_env"], option["default_model"])
    return {
        "value": resolved,
        "label": option["label"],
        "provider": option["provider"],
        "model": model,
        "recommended_for": list(option["recommended_for"]),
        "is_default": resolved == _env_default_model_option(),
    }


def get_public_model_option(value: str) -> dict[str, Any]:
    option = get_model_option(value)
    return {
        "value": option["value"],
        "label": option["label"],
        "recommended_for": option["recommended_for"],
        "is_default": option["is_default"],
    }


def list_model_options() -> list[dict[str, Any]]:
    default_value = _env_default_model_option()
    options: list[dict[str, Any]] = []
    for value in MODEL_OPTIONS:
        option = get_public_model_option(value)
        option["is_default"] = value == default_value
        options.append(option)
    return options
