from typing import List, Optional

from .chunker import Chunk
from .pdf_parser import parse_pdf
from .vector_store import get_store


def index_pdf(file_path: str) -> int:
    """Parse a PDF, chunk it, and index into the vector store.

    Returns the number of chunks indexed.
    """
    doc = parse_pdf(file_path)

    chunks: List[Chunk] = []
    for page in doc.pages:
        page_text = "\n".join(page.text_blocks)
        if not page_text.strip():
            continue
        from .chunker import chunk_by_sections

        page_chunks = chunk_by_sections(
            text=page_text,
            source_file=file_path,
            page_number=page.number,
        )
        chunks.extend(page_chunks)

    store = get_store()
    return store.add_chunks(chunks)


def retrieve_context(
    query: str,
    top_k: int = 5,
    store: Optional["VectorStore"] = None,  # type: ignore
) -> List[dict]:
    """Fetch the most relevant chunks for a query.

    Args:
        query: Natural-language question or research topic.
        top_k: Number of chunks to return.
        store: Optional VectorStore instance (uses singleton if omitted).

    Returns:
        List of dicts with ``text``, ``source_file``, ``page_number``,
        ``section_title``, ``score``.
    """
    from .vector_store import VectorStore

    vs = store or get_store()
    return vs.query(query, top_k=top_k)


def format_context(results: List[dict], max_chars: int = 8000) -> str:
    """Format retrieved chunks into a single context string for an LLM prompt.

    Includes source citations per chunk.
    """
    parts: List[str] = []
    total = 0
    for i, r in enumerate(results):
        citation = (
            f"[{i+1}] Source: {r['source_file']}, "
            f"p. {r['page_number']}"
        )
        if r.get("section_title"):
            citation += f", § {r['section_title']}"
        snippet = f"{citation}\n{r['text']}"
        if total + len(snippet) > max_chars:
            break
        parts.append(snippet)
        total += len(snippet)
    return "\n\n---\n\n".join(parts)
