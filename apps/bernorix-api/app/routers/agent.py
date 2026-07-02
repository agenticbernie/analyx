"""Agent router — LLM-powered extraction and research assistance.

All endpoints are registered under ``/api/v1/agent/`` from the
``include_router()`` call in ``main.py``.
"""

import json
import logging
import os
import time
from typing import Dict, List

from fastapi import APIRouter, Response
from pydantic import BaseModel, Field

from app.agent.prompts import SYSTEM_PROMPT, build_agent_prompt
from app.agent.tools import EXTRACT_PATH_DIAGRAM
from app.services.paper_context import retrieve_paper_context

logger = logging.getLogger(__name__)
router = APIRouter(tags=["agent"])
MAX_EXTRACT_CONTEXT_CHARS = int(os.getenv("MAX_EXTRACT_CONTEXT_CHARS", "120000"))


def _raw_response_preview(response: Dict, max_chars: int = 2000) -> str:
    """Return a bounded JSON preview for validation-failure logging."""
    try:
        raw = json.dumps(response, default=str, ensure_ascii=False)
    except Exception:
        raw = str(response)
    return raw[:max_chars]


def _extraction_warning(error: str) -> str:
    """Map backend/provider errors to concise user-facing warnings."""
    lowered = error.lower()
    if "llm provider failed" in lowered and (
        "429" in lowered or "rate limit" in lowered or "rate-limited" in lowered
    ):
        return (
            "LLM servers are currently busy. "
            "Please try again in 1 minute or add variables manually."
        )
    return f"AI extraction failed: {error}. Add variables manually."


# ── Dynamic timeout formulas ─────────────────────────────────────

def calc_analysis_timeout(context_char_count: int) -> float:
    """Group 3: analysis & output timeout.

    Base 8s for ≤0.5 MB of context text. Add 3s per extra 0.2 MB.
    Cap at 120 s so the frontend never hangs indefinitely.
    """
    base_sec = 8.0
    threshold = 524_288   # 0.5 MB in characters (rough proxy)
    step = 209_715        # 0.2 MB
    penalty = 3.0
    max_sec = 120.0
    if context_char_count <= threshold:
        return base_sec
    extra = (context_char_count - threshold + step - 1) // step
    return min(base_sec + extra * penalty, max_sec)


class ExtractDiagramRequest(BaseModel):
    paper_ids: List[str] = Field(
        ..., description="List of uploaded paper IDs to extract a diagram from."
    )
    mode: str = Field(default="fast", description="Diagram extraction mode")
    model_option: str = Field(
        default="openai-recommended",
        description="Selected LLM model option for extraction",
    )


def _retrieve_paper_context(paper_ids: List[str]):
    """Compatibility wrapper retained for tests and older imports."""
    return retrieve_paper_context(paper_ids, max_chars=MAX_EXTRACT_CONTEXT_CHARS)


@router.post("/extract-diagram")
async def extract_diagram(body: ExtractDiagramRequest, response: Response):
    """Legacy synchronous endpoint. Prefer ``POST /api/v1/jobs/extract-diagram``."""
    _t0 = time.monotonic()
    response.headers["X-Bernorix-Legacy-Endpoint"] = "/api/v1/jobs/extract-diagram"
    logger.info("extract-diagram: incoming paper_ids=%s", body.paper_ids)

    context_payload = _retrieve_paper_context(body.paper_ids)
    if len(context_payload) == 2:
        context, chunks_found_count = context_payload
        truncated = False
    else:
        context, chunks_found_count, truncated = context_payload
    if not context:
        elapsed_ms = (time.monotonic() - _t0) * 1000.0
        logger.info(
            "extract-diagram: paper_ids=%s chunks_found_count=%d total_context_chars=0 elapsed_ms=%.1f",
            body.paper_ids,
            chunks_found_count,
            elapsed_ms,
        )
        return {
            "nodes": [],
            "edges": [],
            "warning": "Could not retrieve paper content from the knowledge base.",
        }

    # Calculate dynamic analysis timeout based on context size.
    context_chars = len(context)
    analysis_timeout = calc_analysis_timeout(context_chars)
    logger.info(
        "extract-diagram: paper_ids=%s chunks_found_count=%d total_context_chars=%d analysis_timeout=%.1fs",
        body.paper_ids,
        chunks_found_count,
        context_chars,
        analysis_timeout,
    )

    prompt = build_agent_prompt(
        rag_context=context,
        user_query=(
            "Extract a conceptual path diagram from the literature above. "
            "Output ONLY the Abstract Logic JSON (nodes with roles and edges "
            "with hypothesis labels). Never output x/y coordinates."
        ),
    )
    messages: List[Dict[str, str]] = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": prompt},
    ]

    try:
        from app.agent.orchestrator import call_llm, extract_diagram_from_response

        response, llm_log = call_llm(
            messages,
            tools=[EXTRACT_PATH_DIAGRAM],
        )
        diagram, error = extract_diagram_from_response(response)

        elapsed_ms = (time.monotonic() - _t0) * 1000.0
        llm_model_used = getattr(llm_log, "model_used", "")
        fallback_triggered = getattr(llm_log, "fallback_triggered", False)
        logger.info(
            "extract-diagram: paper_ids=%s chunks_found_count=%d total_context_chars=%d "
            "llm_model_used=%s fallback_triggered=%s elapsed_ms=%.1f success=%s",
            body.paper_ids,
            chunks_found_count,
            context_chars,
            llm_model_used,
            fallback_triggered,
            elapsed_ms,
            not error,
        )

        if error:
            logger.warning("Diagram extraction returned error: %s", error)
            logger.info(
                "extract-diagram: raw_llm_response_preview=%s",
                _raw_response_preview(response),
            )
            return {
                "nodes": [],
                "edges": [],
                "warning": _extraction_warning(error),
            }

        if truncated:
            diagram["warning"] = (
                "Large legacy sync requests may exceed browser timeouts. "
                "Use /api/v1/jobs/extract-diagram for durable background execution."
            )
        return diagram
    except Exception as exc:
        elapsed_ms = (time.monotonic() - _t0) * 1000.0
        logger.exception(
            "Diagram extraction raised exception paper_ids=%s chunks_found_count=%d elapsed_ms=%.1f",
            body.paper_ids,
            chunks_found_count,
            elapsed_ms,
        )
        return {
            "nodes": [],
            "edges": [],
            "warning": f"AI extraction unavailable: {exc}. Add variables manually.",
        }
