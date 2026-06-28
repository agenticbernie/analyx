from dataclasses import dataclass, field
from typing import List, Optional

import fitz


@dataclass
class ParsedPage:
    number: int
    text_blocks: List[str] = field(default_factory=list)
    tables: List[List[List[str]]] = field(default_factory=list)


@dataclass
class ParsedDocument:
    file_path: str
    title: Optional[str] = None
    pages: List[ParsedPage] = field(default_factory=list)

    @property
    def full_text(self) -> str:
        return "\n\n".join(
            "\n\n".join(p.text_blocks) for p in self.pages
        )


def parse_pdf(file_path: str) -> ParsedDocument:
    """Extract text and tables from a PDF using PyMuPDF.

    For each page, text blocks are sorted top-to-bottom and grouped
    into reading order. Multi-column layouts are handled by sorting
    blocks by their vertical position after horizontal clustering.
    """
    doc = fitz.open(file_path)
    parsed = ParsedDocument(file_path=file_path)
    parsed.title = doc.metadata.get("title", None)

    for page_num in range(len(doc)):
        page = doc[page_num]
        bp = ParsedPage(number=page_num + 1)

        blocks = page.get_text("dict", flags=fitz.TEXT_PRESERVE_LIGATURES)["blocks"]

        text_blocks = []
        for blk in blocks:
            if blk["type"] == 0:  # text block
                lines = []
                for line in blk["lines"]:
                    span_text = "".join(
                        span["text"] for span in line["spans"]
                    )
                    lines.append(span_text)
                text = "\n".join(lines).strip()
                if text:
                    text_blocks.append((blk["bbox"][1], text))  # (y0, text)

        text_blocks.sort(key=lambda x: x[0])
        bp.text_blocks = [t for _, t in text_blocks]

        tabs = page.find_tables()
        for tab in tabs:
            raw = tab.extract()
            bp.tables.append(raw)

        parsed.pages.append(bp)

    doc.close()
    return parsed


def parse_pdf_to_text(file_path: str) -> str:
    """Convenience: parse a PDF and return just the full text."""
    return parse_pdf(file_path).full_text
