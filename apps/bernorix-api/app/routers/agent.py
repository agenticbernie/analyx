"""Agent router — LLM-powered extraction and research assistance.

All endpoints are registered under ``/api/v1/agent/`` from the
``include_router()`` call in ``main.py``.
"""

import json
import logging
import time
from typing import Dict, List, Tuple

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.agent.prompts import SYSTEM_PROMPT, build_agent_prompt
from app.agent.tools import EXTRACT_PATH_DIAGRAM

logger = logging.getLogger(__name__)
router = APIRouter(tags=["agent"])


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


def _retrieve_paper_context(paper_ids: List[str]) -> Tuple[str, int]:
    """Retrieve concatenated chunk text for the given paper IDs.

    Queries the vector store by exact ``paper_id`` metadata and joins all
    matching chunks into a single context string.
    """
    from app.services.vector_store import get_store

    store = get_store()
    parts: List[str] = []
    chunks_found_count = 0

    for pid in paper_ids:
        chunks = store.get_chunks_by_source(pid)
        chunks_found_count += len(chunks)
        logger.info("extract-diagram: paper_id=%s chunks_found_count=%d", pid, len(chunks))
        if not chunks:
            logger.info("No chunks found for paper_id=%s", pid)
            continue
        header = f"--- Paper: {pid} ---"
        texts = [c["text"] for c in chunks if c.get("text")]
        parts.append(header)
        parts.extend(texts)

    return ("\n\n".join(parts) if parts else "", chunks_found_count)


@router.post("/extract-diagram")
async def extract_diagram(body: ExtractDiagramRequest):
    """Extract a path diagram from uploaded papers using the LLM.

    Accepts a list of paper IDs, retrieves their content from the
    vector store, feeds it to the LLM with the
    ``extract_path_diagram`` tool, and returns validated Abstract
    Logic JSON (nodes + edges).

    If extraction fails for any reason, returns an empty diagram
    with a ``warning`` field so the frontend never sees an HTTP
    error.

    A dynamic analysis timeout budget is logged from the total context
    size; the LLM client enforces its own provider timeout.
    """
    _t0 = time.monotonic()
    logger.info("extract-diagram: incoming paper_ids=%s", body.paper_ids)

    context, chunks_found_count = _retrieve_paper_context(body.paper_ids)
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
