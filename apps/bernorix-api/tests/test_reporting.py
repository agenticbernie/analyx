"""Tests for the APA-formatted report generator and fit interpretation."""

import pytest

from app.core.reporting import (
    format_apa_coefficients,
    format_fit_indices_table,
    format_full_report,
    interpret_fit_indices,
)
from app.core.schema import AnalysisResult


# ── fixtures ─────────────────────────────────────────────────────

@pytest.fixture
def pls_result() -> AnalysisResult:
    """A typical PLS-SEM result with coefficients and p-values."""
    return AnalysisResult(
        status="success",
        coefficients={
            "Attitude->Intention": 0.453,
            "SubjectiveNorm->Intention": 0.287,
            "BeliefStrength->Attitude": 0.621,
        },
        p_values={
            "Attitude->Intention": 0.002,
            "SubjectiveNorm->Intention": 0.031,
            "BeliefStrength->Attitude": 0.0004,
        },
        fit_indices={
            "R2_Intention": 0.512,
            "R2_Attitude": 0.386,
            "Alpha_Intention": 0.872,
            "Alpha_Attitude": 0.843,
        },
        execution_time_ms=47.5,
    )


@pytest.fixture
def cb_sem_result() -> AnalysisResult:
    """A typical CB-SEM result with fit indices but no p-values."""
    return AnalysisResult(
        status="success",
        coefficients={
            "L1_x1": 0.734,
            "L1_x2": 0.688,
            "L1_x3": 0.821,
            "L2_x4": 0.759,
            "L2_x5": 0.703,
        },
        p_values={},
        fit_indices={
            "chisq": 24.571,
            "df": 8.0,
            "chisq_pval": 0.002,
            "CFI": 0.947,
            "RMSEA": 0.062,
            "SRMR": 0.041,
        },
        execution_time_ms=349.2,
    )


@pytest.fixture
def error_result() -> AnalysisResult:
    return AnalysisResult(
        status="error",
        coefficients={},
        p_values={},
        fit_indices={},
        error_message="Matrix is singular",
        execution_time_ms=12.3,
    )


# ── format_apa_coefficients ──────────────────────────────────────

class TestFormatApaCoefficients:

    def test_pls_table_structure(self, pls_result: AnalysisResult):
        table = format_apa_coefficients(pls_result)
        assert "Table 1" in table
        assert "Path Coefficients" in table
        assert "Attitude->Intention" in table
        assert "SubjectiveNorm->Intention" in table
        assert "BeliefStrength->Attitude" in table

    def test_p_value_formatting(self, pls_result: AnalysisResult):
        table = format_apa_coefficients(pls_result)
        # Attitude->Intention: p = 0.002 → "0.002**"
        assert "0.002**" in table
        # SubjectiveNorm->Intention: p = 0.031 → "0.031*"
        assert "0.031*" in table
        # BeliefStrength->Attitude: p = 0.0004 → "< .001***"
        assert "< .001***" in table

    def test_coefficient_formatting(self, pls_result: AnalysisResult):
        table = format_apa_coefficients(pls_result)
        assert "0.453" in table
        assert "0.287" in table
        assert "0.621" in table

    def test_legend_present(self, pls_result: AnalysisResult):
        table = format_apa_coefficients(pls_result)
        assert "p < .05" in table
        assert "p < .01" in table
        assert "p < .001" in table

    def test_cb_sem_loadings(self, cb_sem_result: AnalysisResult):
        table = format_apa_coefficients(cb_sem_result)
        assert "L1_x1" in table
        assert "L1_x2" in table
        assert "L2_x4" in table

    def test_cb_sem_no_p_values(self, cb_sem_result: AnalysisResult):
        table = format_apa_coefficients(cb_sem_result)
        assert "—" in table or "0.734" in table

    def test_error_result(self, error_result: AnalysisResult):
        table = format_apa_coefficients(error_result)
        assert "No coefficients" in table

    def test_empty_result(self):
        empty = AnalysisResult(
            status="success", coefficients={}, p_values={}, fit_indices={}, execution_time_ms=0.0,
        )
        table = format_apa_coefficients(empty)
        assert "No coefficients" in table

    def test_custom_title(self, pls_result: AnalysisResult):
        table = format_apa_coefficients(pls_result, title="Table 3")
        assert "Table 3" in table
        assert "Table 1" not in table


# ── format_fit_indices_table ─────────────────────────────────────

class TestFormatFitIndicesTable:

    def test_cb_sem_fit_indices(self, cb_sem_result: AnalysisResult):
        table = format_fit_indices_table(cb_sem_result)
        assert "Table 2" in table
        assert "CFI" in table
        assert "RMSEA" in table
        assert "SRMR" in table
        assert "χ²" in table or "chisq" in table
        assert "0.947" in table
        assert "0.062" in table
        assert "0.041" in table

    def test_pls_fit_indices(self, pls_result: AnalysisResult):
        table = format_fit_indices_table(pls_result)
        assert "R2_Intention" in table
        assert "Alpha_Intention" in table
        assert "0.512" in table
        assert "0.872" in table

    def test_custom_title(self, cb_sem_result: AnalysisResult):
        table = format_fit_indices_table(cb_sem_result, title="Table A1")
        assert "Table A1" in table

    def test_empty_fit_indices(self):
        empty = AnalysisResult(
            status="success", coefficients={}, p_values={}, fit_indices={}, execution_time_ms=0.0,
        )
        table = format_fit_indices_table(empty)
        assert "No fit indices" in table


# ── format_full_report ───────────────────────────────────────────

class TestFormatFullReport:

    def test_combines_tables(self, pls_result: AnalysisResult):
        report = format_full_report(pls_result)
        assert "Table 1" in report
        assert "Table 2" in report
        assert "Path Coefficients" in report
        assert "Attitude->Intention" in report
        assert "R2_Intention" in report or "Fit Index" in report

    def test_error_result(self, error_result: AnalysisResult):
        report = format_full_report(error_result)
        assert "Analysis Error" in report
        assert "Matrix is singular" in report

    def test_custom_titles(self, pls_result: AnalysisResult):
        report = format_full_report(pls_result, table1_title="Coefficients", table2_title="Fit")
        assert "Coefficients" in report
        assert "Fit" in report

    def test_cb_sem_full(self, cb_sem_result: AnalysisResult):
        report = format_full_report(cb_sem_result)
        assert "CFI" in report
        assert "RMSEA" in report
        assert "L1_x1" in report


# ── interpret_fit_indices ────────────────────────────────────────

class TestInterpretFitIndices:

    def test_cb_sem_interpretation(self, cb_sem_result: AnalysisResult):
        text = interpret_fit_indices(cb_sem_result.fit_indices)
        assert "Model Fit Interpretation" in text
        assert "CFI" in text
        assert "RMSEA" in text
        assert "SRMR" in text
        assert "chi-square" in text.lower() or "χ²" in text

    def test_good_fit_classification(self, cb_sem_result: AnalysisResult):
        text = interpret_fit_indices(cb_sem_result.fit_indices)
        # CFI = 0.947 ≥ 0.90 → acceptable; RMSEA = 0.062 → acceptable/good; SRMR = 0.041 → good
        assert "acceptable" in text.lower() or "good" in text.lower()

    def test_poor_fit_detected(self):
        fit = {"CFI": 0.72, "RMSEA": 0.15, "SRMR": 0.14, "chisq": 120.0, "df": 8.0, "chisq_pval": 0.001}
        text = interpret_fit_indices(fit)
        assert "poor" in text.lower()
        assert "revising the model" in text.lower()

    def test_cfi_good_threshold(self):
        # CFI = 0.96 → good
        text = interpret_fit_indices({"CFI": 0.96, "RMSEA": 0.05, "SRMR": 0.04})
        assert "good" in text.lower()

    def test_cfi_acceptable_threshold(self):
        # CFI = 0.92 → acceptable
        text = interpret_fit_indices({"CFI": 0.92, "RMSEA": 0.07, "SRMR": 0.06})
        assert "acceptable" in text.lower()

    def test_empty_fit_indices(self):
        text = interpret_fit_indices({})
        assert "No standard fit indices" in text

    def test_rmsea_text(self):
        text = interpret_fit_indices({"RMSEA": 0.03})
        assert "close model fit" in text.lower()

    def test_rmsea_poor_text(self):
        text = interpret_fit_indices({"RMSEA": 0.15})
        assert "poor model fit" in text.lower()

    def test_srmr_text(self):
        text = interpret_fit_indices({"SRMR": 0.09})
        assert "acceptable" in text.lower()

    def test_chisq_significant(self):
        text = interpret_fit_indices({"chisq": 45.2, "df": 10.0, "chisq_pval": 0.001})
        assert "significant" in text.lower()
        assert "large sample sizes" in text.lower()

    def test_chisq_non_significant(self):
        text = interpret_fit_indices({"chisq": 12.3, "df": 10.0, "chisq_pval": 0.250})
        assert "no statistically significant discrepancy" in text.lower()
