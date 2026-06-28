"""Agent router — LLM-powered extraction and research assistance.

All endpoints are registered under ``/api/v1/agent/`` from the
``include_router()`` call in ``main.py``.
"""

import logging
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
def extract_diagram(body: ExtractDiagramRequest):
    """Extract a path diagram from uploaded papers using the LLM.

    Accepts a list of paper IDs, retrieves their content from the
    vector store, feeds it to the LLM with the
    ``extract_path_diagram`` tool, and returns validated Abstract
    Logic JSON (nodes + edges).

    If extraction fails for any reason, returns an empty diagram
    with a ``warning`` field so the frontend never sees an HTTP
    error.
    """
    context = _retrieve_paper_context(body.paper_ids)
    if not context:
        return {
            "nodes": [],
            "edges": [],
            "warning": "Could not retrieve paper content from the knowledge base.",
        }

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
        response, _log = call_llm(messages, tools=[EXTRACT_PATH_DIAGRAM])
        diagram, error = extract_diagram_from_response(response)

        if error:
            logger.warning("Diagram extraction returned error: %s", error)
            return {
                "nodes": [],
                "edges": [],
                "warning": f"AI extraction failed: {error}. Add variables manually.",
            }

        return diagram
    except Exception as exc:
        logger.exception("Diagram extraction raised exception")
        return {
            "nodes": [],
            "edges": [],
            "warning": f"AI extraction unavailable: {exc}. Add variables manually.",
        }
