import re
from dataclasses import dataclass
from typing import List, Optional


@dataclass
class Chunk:
    text: str
    source_file: str
    page_number: int
    chunk_index: int
    section_title: Optional[str] = None
    paper_id: Optional[str] = None


def chunk_by_sections(
    text: str,
    source_file: str = "",
    page_number: int = 0,
    paper_id: Optional[str] = None,
) -> List[Chunk]:
    """Split text into semantic chunks by section headers and paragraphs.

    Handles PDF-extracted text where line-wrapping may strip blank lines
    between paragraphs. Detects section headings by heuristics:
    short title-case lines, numbered headings, or lines ending with a colon.
    """
    lines = text.split("\n")
    chunks: List[Chunk] = []
    buffer_lines: List[str] = []
    current_title: Optional[str] = None

    def flush() -> None:
        nonlocal buffer_lines
        block = "\n".join(buffer_lines).strip()
        buffer_lines = []
        if not block:
            return
        chunks.append(
            Chunk(
                text=block,
                source_file=source_file,
                page_number=page_number,
                chunk_index=len(chunks),
                section_title=current_title,
                paper_id=paper_id,
            )
        )

    for line in lines:
        stripped = line.strip()
        if not stripped:
            flush()
            continue
        if _is_heading(stripped):
            flush()
            current_title = stripped.rstrip(":").strip()
            continue
        buffer_lines.append(stripped)

    flush()
    return chunks


_heading_pattern = re.compile(
    r"^("
    r"(?:#+\s+.*)"
    r"|(?:\d+\.?\s+[A-Z].*)"
    r"|(?:[A-Z][A-Za-z\s]{2,50})"
    r")$"
)


def _is_heading(line: str) -> bool:
    # Short title-case line (likely a section heading)
    if (
        len(line) < 100
        and line[0].isupper()
        and not line.endswith(".")
        and not line.endswith(",")
    ):
        return True
    return bool(_heading_pattern.match(line))


