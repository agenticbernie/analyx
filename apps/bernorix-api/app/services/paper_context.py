import logging
from typing import List, Tuple

logger = logging.getLogger(__name__)


def retrieve_paper_context(
    paper_ids: List[str],
    max_chars: int | None = None,
) -> Tuple[str, int, bool]:
    """Retrieve concatenated chunk text for the given paper IDs."""
    from app.services.vector_store import get_store

    store = get_store()
    parts: List[str] = []
    chunks_found_count = 0

    for pid in paper_ids:
        chunks = store.get_chunks_by_source(pid)
        chunks_found_count += len(chunks)
        logger.info("paper-context: paper_id=%s chunks_found_count=%d", pid, len(chunks))
        if not chunks:
            continue

        header = f"--- Paper: {pid} ---"
        texts = [chunk["text"] for chunk in chunks if chunk.get("text")]
        parts.append(header)
        parts.extend(texts)

    context = "\n\n".join(parts) if parts else ""
    truncated = False
    if max_chars is not None and len(context) > max_chars:
        context = context[:max_chars]
        truncated = True

    return context, chunks_found_count, truncated
