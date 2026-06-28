"""Template-based interpretation of SEM fit indices.

Uses standard thresholds (Hu & Bentler, 1999; Browne & Cudeck, 1993)
to classify model fit and generate human-readable narrative summaries.
"""

from typing import Dict, Optional

# ── thresholds ───────────────────────────────────────────────────

CFI_THRESHOLDS = {
    "good": 0.95,
    "acceptable": 0.90,
}

RMSEA_THRESHOLDS = {
    "good": 0.06,
    "acceptable": 0.08,
}

SRMR_THRESHOLDS = {
    "good": 0.08,
    "acceptable": 0.10,
}

CHISQ_PVAL_THRESHOLD = 0.05


def _classify(value: float, thresholds: Dict[str, float]) -> str:
    """Classify a fit-index value against good/acceptable thresholds."""
    good_val = thresholds.get("good", 0.0)
    acceptable_val = thresholds.get("acceptable", 0.0)

    if "CFI" in str(thresholds):
        # CFI: higher is better
        if value >= good_val:
            return "good"
        if value >= acceptable_val:
            return "acceptable"
        return "poor"
    # RMSEA / SRMR: lower is better
    if value <= good_val:
        return "good"
    if value <= acceptable_val:
        return "acceptable"
    return "poor"


def _cfi_text(value: float) -> str:
    cls = _classify(value, CFI_THRESHOLDS)
    if cls == "good":
        return (
            f"The Comparative Fit Index (CFI = {value:.3f}) exceeds the "
            f"recommended threshold of {CFI_THRESHOLDS['good']:.2f}, "
            f"indicating good model fit."
        )
    if cls == "acceptable":
        return (
            f"The Comparative Fit Index (CFI = {value:.3f}) meets the "
            f"minimum threshold of {CFI_THRESHOLDS['acceptable']:.2f}, "
            f"indicating acceptable model fit."
        )
    return (
        f"The Comparative Fit Index (CFI = {value:.3f}) falls below the "
        f"recommended threshold of {CFI_THRESHOLDS['acceptable']:.2f}, "
        f"suggesting poor model fit."
    )


def _rmsea_text(value: float) -> str:
    cls = _classify(value, RMSEA_THRESHOLDS)
    if cls == "good":
        return (
            f"The Root Mean Square Error of Approximation "
            f"(RMSEA = {value:.3f}) is below the stringent cutoff of "
            f"{RMSEA_THRESHOLDS['good']:.2f}, indicating close model fit."
        )
    if cls == "acceptable":
        return (
            f"The Root Mean Square Error of Approximation "
            f"(RMSEA = {value:.3f}) is within the acceptable range "
            f"(≤ {RMSEA_THRESHOLDS['acceptable']:.2f}), indicating "
            f"reasonable model fit."
        )
    return (
        f"The Root Mean Square Error of Approximation "
        f"(RMSEA = {value:.3f}) exceeds the acceptable threshold of "
        f"{RMSEA_THRESHOLDS['acceptable']:.2f}, suggesting poor model fit."
    )


def _srmr_text(value: float) -> str:
    cls = _classify(value, SRMR_THRESHOLDS)
    if cls == "good":
        return (
            f"The Standardised Root Mean Square Residual "
            f"(SRMR = {value:.3f}) is below the recommended cutoff of "
            f"{SRMR_THRESHOLDS['good']:.2f}, indicating good fit."
        )
    if cls == "acceptable":
        return (
            f"The Standardised Root Mean Square Residual "
            f"(SRMR = {value:.3f}) is within the acceptable range "
            f"(≤ {SRMR_THRESHOLDS['acceptable']:.2f})."
        )
    return (
        f"The Standardised Root Mean Square Residual "
        f"(SRMR = {value:.3f}) exceeds the acceptable threshold of "
        f"{SRMR_THRESHOLDS['acceptable']:.2f}, suggesting poor fit."
    )


def _chisq_text(chisq: float, df_val: float, pval: Optional[float]) -> str:
    parts = [f"The chi-square test of model fit is significant "
             f"(χ² = {chisq:.3f}, df = {int(df_val)}"]
    if pval is not None:
        if pval < 0.001:
            parts.append(", p < .001")
        else:
            parts.append(f", p = {pval:.3f}")
    parts.append(").")
    if pval is not None and pval < CHISQ_PVAL_THRESHOLD:
        parts.append(
            " This indicates a statistically significant discrepancy "
            "between the model-implied and observed covariance matrices. "
            "However, the χ² test is sensitive to large sample sizes; "
            "supplementary fit indices (CFI, RMSEA, SRMR) should be "
            "used for overall model evaluation."
        )
    else:
        parts.append(
            " This indicates no statistically significant discrepancy "
            "between the model-implied and observed covariance matrices, "
            "supporting good model fit."
        )
    return "".join(parts)


# ── public API ───────────────────────────────────────────────────

def interpret_fit_indices(fit_indices: Dict[str, float]) -> str:
    """Generate a template-based interpretation paragraph for SEM
    fit indices.

    Supports CFI, RMSEA, SRMR, and χ² statistics.  Unrecognised
    indices are silently ignored.

    Args:
        fit_indices: Dictionary of fit-index names to values as
                     produced by ``AnalysisResult.fit_indices``.

    Returns:
        A human-readable narrative paragraph string.
    """
    sentences: list[str] = []

    has_chisq = "chisq" in fit_indices
    has_cfi = "CFI" in fit_indices
    has_rmsea = "RMSEA" in fit_indices
    has_srmr = "SRMR" in fit_indices

    if not (has_chisq or has_cfi or has_rmsea or has_srmr):
        return "*(No standard fit indices available for interpretation.)*"

    # Opening sentence
    sentences.append(
        "**Model Fit Interpretation**"
    )
    sentences.append("")

    if has_chisq:
        chisq = fit_indices["chisq"]
        df_val = fit_indices.get("df", 0.0)
        pval = fit_indices.get("chisq_pval")
        sentences.append(_chisq_text(chisq, df_val, pval))
        sentences.append("")

    if has_cfi:
        sentences.append(_cfi_text(fit_indices["CFI"]))
        sentences.append("")

    if has_rmsea:
        sentences.append(_rmsea_text(fit_indices["RMSEA"]))
        sentences.append("")

    if has_srmr:
        sentences.append(_srmr_text(fit_indices["SRMR"]))
        sentences.append("")

    # Overall summary
    if has_cfi and has_rmsea and has_srmr:
        cfi_cls = _classify(fit_indices["CFI"], CFI_THRESHOLDS)
        rmsea_cls = _classify(fit_indices["RMSEA"], RMSEA_THRESHOLDS)
        srmr_cls = _classify(fit_indices["SRMR"], SRMR_THRESHOLDS)
        cls_list = [cfi_cls, rmsea_cls, srmr_cls]

        if all(c == "good" for c in cls_list):
            sentences.append(
                "**Overall**, all fit indices meet stringent thresholds, "
                "providing strong evidence of good model fit."
            )
        elif any(c == "poor" for c in cls_list):
            poor_count = sum(1 for c in cls_list if c == "poor")
            if poor_count >= 2:
                sentences.append(
                    "**Overall**, multiple fit indices suggest poor model fit. "
                    "Consider revising the model structure (e.g., adding "
                    "theoretically justified paths, correlating error terms, "
                    "or removing non-significant paths)."
                )
            else:
                sentences.append(
                    "**Overall**, most fit indices indicate acceptable to "
                    "good model fit, although one index falls below "
                    "recommended thresholds. Results should be interpreted "
                    "with caution."
                )
        else:
            sentences.append(
                "**Overall**, the fit indices collectively indicate "
                "acceptable to good model fit."
            )
        sentences.append("")

    if has_rmsea:
        sentences.append(
            "*Note.* RMSEA thresholds: ≤ .06 = good; ≤ .08 = acceptable "
            "(Hu & Bentler, 1999; Browne & Cudeck, 1993)."
        )

    return "\n".join(sentences)
