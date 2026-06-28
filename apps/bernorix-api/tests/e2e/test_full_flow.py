"""E2E test: PDF upload → Path Diagram → CSV upload → PLS-SEM → SPSS export.

Simulates the full "candy" flow end-to-end by calling the SDK functions
directly (no HTTP server needed).  Asserts the < 3 s execution constraint
and validates every artifact along the pipeline.
"""

import os
import tempfile
import time

import numpy as np
import pandas as pd
import pytest

from app.core.schema import AnalysisRequest, AnalysisResult
from app.core.sdk import core


# ── helpers ─────────────────────────────────────────────────────

SEM_NROWS = 500
SEM_NCOLS = 6


def _make_sem_dataset(path: str, nrows: int = SEM_NROWS) -> None:
    """Generate a synthetic SEM dataset with three latent constructs.

    Latent structure (single-item indicators for simplicity):
      Attitude, Norm → Intention
    """
    rng = np.random.default_rng(42)

    Attitude = rng.normal(0, 1, nrows)
    Norm = rng.normal(0, 1, nrows)

    Intention = 0.6 * Attitude + 0.4 * Norm + rng.normal(0, 0.5, nrows)

    df = pd.DataFrame({
        "Attitude": Attitude,
        "Norm": Norm,
        "Intention": Intention,
        # Extra columns that can serve as additional indicators
        "Attitude2": Attitude + rng.normal(0, 0.2, nrows),
        "Norm2": Norm + rng.normal(0, 0.2, nrows),
        "Intention2": Intention + rng.normal(0, 0.2, nrows),
    })
    df.to_csv(path, index=False)


# ── tests ───────────────────────────────────────────────────────

class TestFullCandyFlow:

    @pytest.fixture(autouse=True)
    def _setup(self):
        """Create a temporary CSV dataset for the test session."""
        with tempfile.NamedTemporaryFile(
            suffix=".csv", delete=False, mode="w"
        ) as f:
            self.data_path = f.name
            _make_sem_dataset(f.name)
        yield
        if os.path.exists(self.data_path):
            os.unlink(self.data_path)

    # -- Step 1: Preprocessing (simulates CSV upload + cleaning) ---

    def test_step1_preprocessing(self):
        """Upload CSV → auto-detect variables → cleaning report."""
        report = core.preprocess(
            data_file_path=self.data_path,
            missing_strategy="mean_imputation",
            vif_threshold=5.0,
        )

        assert report.original_shape[0] == SEM_NROWS
        assert report.original_shape[1] == SEM_NCOLS
        assert len(report.variables) == SEM_NCOLS

        # Every variable should have a report entry
        for var_report in report.variables:
            assert var_report.mean is not None

    # -- Step 2: PLS-SEM execution (< 3 s constraint) ------------

    def test_step2_pls_sem_under_3s(self):
        """Run PLS-SEM → assert coefficients, p-values, fit indices
        and that wall-clock time is < 3000 ms."""
        model_syntax = (
            "Intention ~ Attitude + Norm\n"
            "Intention2 ~ Attitude2 + Norm2"
        )

        request = AnalysisRequest(
            method="pls_sem",
            model_syntax=model_syntax,
            data_file_path=self.data_path,
        )

        result = core.run_analysis(request)

        # Must succeed
        assert result.status == "success", (
            f"PLS-SEM failed: {result.error_message}"
        )
        assert result.execution_time_ms < 3000.0, (
            f"PLS-SEM took {result.execution_time_ms:.1f} ms, "
            f"exceeds 3000 ms limit"
        )

        # Must produce coefficients
        assert len(result.coefficients) > 0
        for label, coef in result.coefficients.items():
            assert isinstance(coef, float)
            assert coef != 0.0, f"Coefficient {label} is zero"

        # Must produce p-values
        assert len(result.p_values) > 0
        for label, p in result.p_values.items():
            assert 0.0 <= p <= 1.0, (
                f"p-value {label} = {p} outside [0, 1]"
            )

        # Must produce R² fit indices
        assert any(k.startswith("R2_") for k in result.fit_indices), (
            "No R² fit indices found"
        )

        # Effect signs should be reasonable (non-zero)
        for label, coef in result.coefficients.items():
            assert abs(coef) > 1e-10, (
                f"Coefficient {label} = {coef} is near-zero"
            )

        # -- Step 3: CB-SEM execution (alternative method) -----------

    def test_step3_cb_sem_under_3s(self):
        """Run CB-SEM → assert fit indices and < 3 s execution."""
        model_syntax = (
            "F1 =~ Attitude + Attitude2\n"
            "F2 =~ Norm + Norm2\n"
            "F3 =~ Intention + Intention2"
        )

        request = AnalysisRequest(
            method="cb_sem",
            model_syntax=model_syntax,
            data_file_path=self.data_path,
        )

        result = core.run_analysis(request)

        assert result.status == "success", (
            f"CB-SEM failed: {result.error_message}"
        )
        assert result.execution_time_ms < 3000.0, (
            f"CB-SEM took {result.execution_time_ms:.1f} ms, "
            f"exceeds 3000 ms limit"
        )

        # Should have factor loadings
        assert len(result.coefficients) > 0

        # Should have standard fit indices
        fit_keys = set(result.fit_indices.keys())
        assert "CFI" in fit_keys or "chisq" in fit_keys, (
            f"No fit indices produced: {fit_keys}"
        )

    # -- Step 4: SPSS syntax export -------------------------------

    def test_step4_export_spss_syntax(self):
        """Export the PLS-SEM model to an SPSS .sps syntax file."""
        model_syntax = "Intention ~ Attitude + Norm"

        syntax = core.export_syntax(
            model_syntax=model_syntax,
            target="spss",
            data_file_path="data.csv",
            analysis_type="regression",
        )

        assert "Generated by Bernorix" in syntax
        assert "REGRESSION" in syntax
        assert "/DEPENDENT" in syntax.upper()
        assert "METHOD=ENTER" in syntax
        assert "EXECUTE." in syntax

    # -- Step 5: Stata syntax export ------------------------------

    def test_step5_export_stata_syntax(self):
        """Export the model to Stata .do syntax."""
        model_syntax = "Intention ~ Attitude + Norm"

        syntax = core.export_syntax(
            model_syntax=model_syntax,
            target="stata",
            data_file_path="data.dta",
            analysis_type="regression",
        )

        assert "regress" in syntax.lower()
        assert "Intention" in syntax
        assert "Attitude" in syntax

    # -- Step 6: AMOS syntax export ------------------------------

    def test_step6_export_amos_syntax(self):
        """Export the model to AMOS .amw XML."""
        model_syntax = "F1 =~ x1 + x2 + x3\nF2 =~ y1 + y2 + y3\nF2 ~ F1"

        syntax = core.export_syntax(
            model_syntax=model_syntax,
            target="amos",
            data_file_path="data.csv",
            analysis_type="regression",
        )

        assert "<Model" in syntax or "<?xml" in syntax
        assert "F1" in syntax
        assert "F2" in syntax

    # -- Step 7: APA report generation ---------------------------

    def test_step7_apa_report(self):
        """Run analysis → generate APA-formatted report."""
        from app.core.reporting import format_full_report, interpret_fit_indices

        model_syntax = "Intention ~ Attitude + Norm"
        request = AnalysisRequest(
            method="pls_sem",
            model_syntax=model_syntax,
            data_file_path=self.data_path,
        )
        result = core.run_analysis(request)

        assert result.status == "success"

        report = format_full_report(result)
        assert "Table 1" in report
        assert "Table 2" in report
        assert "Attitude->Intention" in report or "Path Coefficients" in report

        interpretation = interpret_fit_indices(result.fit_indices)
        assert "R²" in interpretation or "Model Fit" in interpretation or "(No" in interpretation

    # -- Step 8: Full pipeline timing (cumulative) ----------------

    def test_step8_full_pipeline_under_10s(self):
        """End-to-end: preprocess → PLS-SEM → export → report.
        Entire pipeline must finish under 10 seconds."""
        t0 = time.perf_counter()

        # Preprocess
        report = core.preprocess(
            data_file_path=self.data_path,
            missing_strategy="mean_imputation",
        )
        assert report.original_shape[0] == SEM_NROWS

        # PLS-SEM
        result = core.run_analysis(
            AnalysisRequest(
                method="pls_sem",
                model_syntax="Intention ~ Attitude + Norm\nIntention2 ~ Attitude2 + Norm2",
                data_file_path=self.data_path,
            )
        )
        assert result.status == "success"

        # SPSS export
        spss_syntax = core.export_syntax(
            model_syntax="Intention ~ Attitude + Norm",
            target="spss",
        )
        assert "REGRESSION" in spss_syntax

        # APA report
        from app.core.reporting import format_full_report
        report_text = format_full_report(result)
        assert "Table 1" in report_text

        elapsed = time.perf_counter() - t0
        assert elapsed < 10.0, (
            f"Full pipeline took {elapsed:.2f}s, exceeds 10s limit"
        )
