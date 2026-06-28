import pytest

from app.agent.error_analysis import (
    Suggestion,
    analyze_error,
    should_retry,
)

SYNTAX = "Intention ~ Attitude + SubjectiveNorm\nAttitude ~ BeliefStrength"


class TestAnalyzeError:
    def test_singular_matrix(self):
        result = analyze_error("LinAlgError: Matrix is singular", SYNTAX)
        assert "Singular" in result.title
        assert result.confidence >= 0.8

    def test_convergence_failure(self):
        result = analyze_error("L-BFGS-B failed to converge", SYNTAX)
        assert "Converge" in result.title
        assert "converge" in result.title.lower()
        assert "optimizer" in result.description.lower()

    def test_heywood_case(self):
        result = analyze_error(
            "Negative variance estimate for e1 (Heywood case)", SYNTAX
        )
        assert "Heywood" in result.title
        assert result.confidence >= 0.8

    def test_insufficient_observations(self):
        result = analyze_error(
            "The model has more variables than observations (n < k)", SYNTAX
        )
        assert "Observations" in result.title or "Insufficient" in result.title
        assert result.confidence >= 0.9

    def test_non_positive_definite(self):
        result = analyze_error(
            "The covariance matrix is not positive definite", SYNTAX
        )
        assert "Positive" in result.title or "Definite" in result.title

    def test_zero_variance(self):
        result = analyze_error("Variable 'X1' has zero variance", SYNTAX)
        assert "Zero" in result.title or "Variance" in result.title

    def test_unknown_error(self):
        result = analyze_error("Something completely unexpected happened", SYNTAX)
        assert "Unknown" in result.title
        assert result.confidence < 0.5

    def test_retry_reduces_confidence(self):
        r1 = analyze_error("singular matrix", SYNTAX, retry_count=0)
        r2 = analyze_error("singular matrix", SYNTAX, retry_count=1)
        assert r2.confidence < r1.confidence

    def test_max_retries_message(self):
        result = analyze_error("singular matrix", SYNTAX, retry_count=2)
        assert "Max Retries" in result.title
        assert result.confidence == 0.0

    def test_suggestion_dataclass(self):
        s = Suggestion(
            title="Test",
            description="A test suggestion",
            suggested_syntax_change="Add covariance",
            confidence=0.8,
        )
        assert s.title == "Test"
        assert s.confidence == 0.8


class TestShouldRetry:
    def test_error_with_retries_left(self):
        assert should_retry("error", "singular matrix", 0, 2) is True
        assert should_retry("error", "singular matrix", 1, 2) is True

    def test_error_no_retries_left(self):
        assert should_retry("error", "singular matrix", 2, 2) is False

    def test_success_no_retry(self):
        assert should_retry("success", None, 0, 2) is False

    def test_no_error_message(self):
        assert should_retry("error", None, 0, 2) is False
        assert should_retry("error", "", 0, 2) is False
