"""Agent router — LLM-powered extraction and research assistance.

All endpoints are registered under ``/api/v1/agent/`` from the
``include_router()`` call in ``main.py``.
"""

import asyncio
import logging
import time
from typing import Dict, List

from fastapi import APIRouter
from pydantic import BaseModel, Field

from app.agent import (
    EXTRACT_PATH_DIAGRAM,
    SYSTEM_PROMPT,
    build_agent_prompt,
    extract_diagram_from_response,
)
from app.agent.orchestrator import call_llm
from app.services.vector_store import get_store

logger = logging.getLogger(__name__)
router = APIRouter(tags=["agent"])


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


def _retrieve_paper_context(paper_ids: List[str]) -> str:
    """Retrieve concatenated chunk text for the given paper IDs.

    Queries the vector store using the local filename convention
    ``{paper_id}_*`` and joins all matching chunks into a single
    context string.
    """
    store = get_store()
    parts: List[str] = []

    for pid in paper_ids:
        chunks = store.get_chunks_by_source(pid)
        if not chunks:
            logger.info("No chunks found for paper_id=%s", pid)
            continue
        header = f"--- Paper: {pid} ---"
        texts = [c["text"] for c in chunks if c.get("text")]
        parts.append(header)
        parts.extend(texts)

    return "\n\n".join(parts) if parts else ""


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

    Processing runs with a dynamic analysis timeout calculated from
    the total context size retrieved.
    """
    _t0 = time.monotonic()

    context = _retrieve_paper_context(body.paper_ids)
    if not context:
        return {
            "nodes": [],
            "edges": [],
            "warning": "Could not retrieve paper content from the knowledge base.",
        }

    # Calculate dynamic analysis timeout based on context size.
    context_chars = len(context)
    analysis_timeout = calc_analysis_timeout(context_chars)
    logger.info(
        "extract-diagram: context=%d chars, analysis_timeout=%.1fs",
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
        response, _log = await asyncio.wait_for(
            asyncio.to_thread(call_llm, messages, [EXTRACT_PATH_DIAGRAM]),
            timeout=analysis_timeout,
        )
        diagram, error = extract_diagram_from_response(response)

        elapsed = time.monotonic() - _t0
        logger.info(
            "extract-diagram: elapsed=%.1fs timeout=%.1fs success=%s",
            elapsed,
            analysis_timeout,
            not error,
        )

        if error:
            logger.warning("Diagram extraction returned error: %s", error)
            return {
                "nodes": [],
                "edges": [],
                "warning": f"AI extraction failed: {error}. Add variables manually.",
            }

        return diagram
    except asyncio.TimeoutError:
        elapsed = time.monotonic() - _t0
        logger.warning(
            "extract-diagram timed out after %.1fs (timeout=%.1fs)",
            elapsed,
            analysis_timeout,
        )
        return {
            "nodes": [],
            "edges": [],
            "warning": f"AI extraction timed out after {int(analysis_timeout)}s. "
            "Try with fewer papers or smaller files.",
        }
    except Exception as exc:
        logger.exception("Diagram extraction raised exception")
        return {
            "nodes": [],
            "edges": [],
            "warning": f"AI extraction unavailable: {exc}. Add variables manually.",
        }
