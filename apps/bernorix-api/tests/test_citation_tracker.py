"""Tests for the citation provenance tracker (Research Integrity Mode)."""

import pytest

from app.agent.citation_tracker import (
    CITATION_PATTERN,
    Citation,
    CitationTracker,
    parse_citations,
    strip_citation_markers,
)


class TestParseCitations:

    def test_parses_single_citation(self):
        text = "Attitude is a key predictor [Citation: paper_a.pdf, p. 12]."
        citations = parse_citations(text)
        assert len(citations) == 1
        assert citations[0].source_file == "paper_a.pdf"
        assert citations[0].page_number == 12

    def test_parses_multiple_citations(self):
        text = (
            "Attitude predicts intention [Citation: paper_a.pdf, p. 12]. "
            "Norm also matters [Citation: paper_b.pdf, p. 5]."
        )
        citations = parse_citations(text)
        assert len(citations) == 2
        assert citations[0].source_file == "paper_a.pdf"
        assert citations[1].source_file == "paper_b.pdf"

    def test_parses_page_variant(self):
        text = "Found evidence [Citation: study.pdf, Page 34]."
        citations = parse_citations(text)
        assert len(citations) == 1
        assert citations[0].page_number == 34

    def test_no_citations(self):
        assert parse_citations("No citations here.") == []

    def test_empty_string(self):
        assert parse_citations("") == []


class TestStripCitationMarkers:

    def test_strips_single(self):
        clean = strip_citation_markers(
            "Attitude [Citation: a.pdf, p. 1] predicts intention."
        )
        assert clean == "Attitude predicts intention."

    def test_strips_multiple(self):
        clean = strip_citation_markers(
            "X [Citation: a.pdf, p. 1] and Y [Citation: b.pdf, p. 2]."
        )
        assert clean == "X and Y."

    def test_no_markers(self):
        clean = strip_citation_markers("Plain text.")
        assert clean == "Plain text."

    def test_empty_string(self):
        assert strip_citation_markers("") == ""


class TestCitationRegex:

    def test_matches_standard_format(self):
        assert CITATION_PATTERN.match("[Citation: paper_a.pdf, p. 12]")

    def test_matches_page_capitalized(self):
        assert CITATION_PATTERN.match("[Citation: paper_a.pdf, Page 12]")

    def test_matches_multiword_source(self):
        m = CITATION_PATTERN.search(
            "[Citation: The Theory of Planned Behavior, p. 42]"
        )
        assert m is not None
        assert m.group(1) == "The Theory of Planned Behavior"
        assert m.group(2) == "42"

    def test_does_not_match_plain_brackets(self):
        assert not CITATION_PATTERN.match("[just a note]")


class TestCitationTracker:

    def test_record_variable(self):
        tracker = CitationTracker()
        entry = tracker.record(
            "Attitude",
            "variable",
            [Citation("paper_a.pdf", 12)],
        )
        assert entry.claim == "Attitude"
        assert not entry.is_ai_synthesized
        assert len(entry.citations) == 1

    def test_record_ai_synthesized(self):
        tracker = CitationTracker()
        entry = tracker.record("Intention", "variable")
        assert entry.is_ai_synthesized

    def test_lookup_case_insensitive(self):
        tracker = CitationTracker()
        tracker.record("Attitude", "variable", [Citation("a.pdf", 1)])
        entry = tracker.lookup("attitude")
        assert entry is not None
        assert entry.claim == "Attitude"

    def test_lookup_missing(self):
        tracker = CitationTracker()
        assert tracker.lookup("nonexistent") is None

    def test_has_citations(self):
        tracker = CitationTracker()
        tracker.record("Attitude", "variable", [Citation("a.pdf", 1)])
        assert tracker.has_citations("Attitude")

    def test_has_no_citations_for_ai_synthesized(self):
        tracker = CitationTracker()
        tracker.record("Intention", "variable")
        assert not tracker.has_citations("Intention")

    def test_ai_synthesized_list(self):
        tracker = CitationTracker()
        tracker.record("Cited", "variable", [Citation("a.pdf", 1)])
        tracker.record("AI", "variable")
        syn = tracker.ai_synthesized()
        assert len(syn) == 1
        assert syn[0].claim == "AI"

    def test_all_cited(self):
        tracker = CitationTracker()
        tracker.record("Cited", "variable", [Citation("a.pdf", 1)])
        tracker.record("AI", "variable")
        cited = tracker.all_cited()
        assert len(cited) == 1
        assert cited[0].claim == "Cited"

    def test_to_dict(self):
        tracker = CitationTracker()
        tracker.record("Attitude", "variable", [Citation("a.pdf", 12)])
        d = tracker.to_dict()
        assert len(d) == 1
        assert d[0]["claim"] == "Attitude"
        assert d[0]["citations"][0]["source_file"] == "a.pdf"
        assert d[0]["citations"][0]["page_number"] == 12

    def test_reset(self):
        tracker = CitationTracker()
        tracker.record("Attitude", "variable", [Citation("a.pdf", 1)])
        tracker.reset()
        assert tracker.lookup("Attitude") is None

    def test_record_from_text_with_citations(self):
        tracker = CitationTracker()
        entries = tracker.record_from_text(
            "Attitude predicts intention [Citation: a.pdf, p. 12]. "
            "Norm also matters [Citation: b.pdf, p. 5]."
        )
        assert len(entries) >= 2
        for entry in entries:
            assert len(entry.citations) > 0

    def test_record_from_text_ai_synthesized(self):
        tracker = CitationTracker()
        entries = tracker.record_from_text(
            "This is an unsupported claim."
        )
        assert len(entries) >= 1
        for entry in entries:
            assert entry.is_ai_synthesized
