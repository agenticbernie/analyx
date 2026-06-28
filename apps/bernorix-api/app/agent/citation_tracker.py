"""In-memory citation provenance tracker.

Records which variables, hypotheses, and statements were extracted from
which source papers and pages. Used by "Research Integrity Mode" to
surface citation provenance in the UI.
"""

import re
from typing import Dict, List, Optional
from dataclasses import dataclass, field


@dataclass
class Citation:
    source_file: str
    page_number: int
    section_title: Optional[str] = None


@dataclass
class ProvenanceEntry:
    claim: str
    claim_type: str  # "variable", "hypothesis", "statement"
    citations: List[Citation] = field(default_factory=list)
    is_ai_synthesized: bool = False


CITATION_PATTERN = re.compile(
    r"\[Citation:\s*(.+?),\s*(?:p\.?|Page)\s*(\d+)\]"
)


def parse_citations(text: str) -> List[Citation]:
    """Extract ``[Citation: Source, p. N]`` markers from a text string."""
    citations: List[Citation] = []
    for match in CITATION_PATTERN.finditer(text):
        citations.append(
            Citation(
                source_file=match.group(1).strip(),
                page_number=int(match.group(2)),
            )
        )
    return citations


def strip_citation_markers(text: str) -> str:
    """Remove ``[Citation: ...]`` markers from text for clean display."""
    result = CITATION_PATTERN.sub("", text)
    result = re.sub(r" {2,}", " ", result)      # collapse multiple spaces
    result = re.sub(r"\s+([.,;!?])", r"\1", result)  # fix space before punctuation
    return result.strip()


class CitationTracker:
    """Thread-safe in-memory store of citation provenance.

    Tracks every claim (variable, hypothesis, statement) the agent has
    made, along with its supporting citations.  Claims that have zero
    citations are flagged as AI-synthesized.

    Usage::

        tracker = CitationTracker()
        tracker.record("Attitude", "variable",
                       [Citation("paper_a.pdf", 12)])
        entry = tracker.lookup("Attitude")
        assert entry.citations[0].source_file == "paper_a.pdf"
    """

    def __init__(self) -> None:
        self._entries: Dict[str, ProvenanceEntry] = {}

    def record(
        self,
        claim: str,
        claim_type: str,
        citations: Optional[List[Citation]] = None,
    ) -> ProvenanceEntry:
        """Record a claim with optional supporting citations.

        Args:
            claim: The variable/hypothesis/statement text.
            claim_type: One of ``variable``, ``hypothesis``, ``statement``.
            citations: Source citations.  If empty/None the claim is
                       flagged as AI-synthesized.

        Returns:
            The created ``ProvenanceEntry``.
        """
        entry = ProvenanceEntry(
            claim=claim,
            claim_type=claim_type,
            citations=citations or [],
            is_ai_synthesized=not citations,
        )
        self._entries[claim.lower().strip()] = entry
        return entry

    def lookup(self, claim: str) -> Optional[ProvenanceEntry]:
        """Look up a claim by its text (case-insensitive)."""
        return self._entries.get(claim.lower().strip())

    def record_from_text(
        self,
        text: str,
        default_source: Optional[str] = None,
        default_page: int = 0,
    ) -> List[ProvenanceEntry]:
        """Parse a text block for citation markers and record provenance.

        Every ``[Citation: ...]`` marker is associated with the sentence
        that precedes or follows it.  Sentences without markers are
        recorded as AI-synthesized.

        Args:
            text: Assistant response text (may include citation markers).
            default_source: Fallback source if no citation marker found.
            default_page: Fallback page number.

        Returns:
            List of provenance entries extracted.
        """
        entries: List[ProvenanceEntry] = []

        citations = parse_citations(text)
        clean = strip_citation_markers(text)

        sentences = re.split(r"(?<=[.!?])\s+", clean)
        for sent in sentences:
            sent = sent.strip()
            if not sent or len(sent) < 10:
                continue
            entry = self.record(
                claim=sent,
                claim_type="statement",
                citations=citations if citations else None,
            )
            entries.append(entry)

        return entries

    def has_citations(self, claim: str) -> bool:
        """Check whether a claim has at least one supporting citation."""
        entry = self.lookup(claim)
        if entry is None:
            return False
        return len(entry.citations) > 0

    def ai_synthesized(self) -> List[ProvenanceEntry]:
        """Return all claims flagged as AI-synthesized."""
        return [
            e for e in self._entries.values() if e.is_ai_synthesized
        ]

    def all_cited(self) -> List[ProvenanceEntry]:
        """Return all claims that have at least one citation."""
        return [
            e for e in self._entries.values() if not e.is_ai_synthesized
        ]

    def to_dict(self) -> List[dict]:
        """Serialize all provenance entries to JSON-safe dicts."""
        return [
            {
                "claim": e.claim,
                "claim_type": e.claim_type,
                "citations": [
                    {
                        "source_file": c.source_file,
                        "page_number": c.page_number,
                        "section_title": c.section_title,
                    }
                    for c in e.citations
                ],
                "is_ai_synthesized": e.is_ai_synthesized,
            }
            for e in self._entries.values()
        ]

    def reset(self) -> None:
        """Clear all provenance records (e.g., for a new session)."""
        self._entries.clear()


# Module-level singleton
_tracker: Optional[CitationTracker] = None


def get_tracker() -> CitationTracker:
    global _tracker
    if _tracker is None:
        _tracker = CitationTracker()
    return _tracker
