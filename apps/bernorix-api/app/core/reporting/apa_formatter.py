"""APA 7th edition Markdown table formatter for AnalysisResult.

Converts engine output into publication-ready tables using strict APA
conventions: p-values to 3 decimal places, significance asterisks
(* p < .05, ** p < .01, *** p < .001), and proper header alignment.
"""

import re
from typing import Dict, List, Tuple

from app.core.schema import AnalysisResult

# ── significance helpers ─────────────────────────────────────────

_SIGNIFICANCE_THRESHOLDS: List[Tuple[float, str]] = [
    (0.001, "***"),
    (0.01, "**"),
    (0.05, "*"),
]

_LEGEND = (
    "* p < .05.  ** p < .01.  *** p < .001."
)


def _p_stars(p: float) -> str:
    """Return the APA significance star string for a p-value."""
    for threshold, stars in _SIGNIFICANCE_THRESHOLDS:
        if p < threshold:
            return stars
    return ""


def _fmt_p(p: float) -> str:
    """Format a p-value to 3 decimal places per APA 7th ed.

    Special cases: p < .001 is displayed as '< .001'.
    """
    if p < 0.001:
        return "< .001"
    return f"{p:.3f}"


def _fmt_coef(v: float) -> str:
    """Format a coefficient (standardised beta / loading) to 3 decimals."""
    return f"{v:.3f}"


def _coefficient_rows(coefficients: Dict[str, float], p_values: Dict[str, float]) -> List[Dict[str, str]]:
    """Build structured rows from the coefficient + p-value maps.

    Handles all key formats produced by the three engines:
      - PLS:          ``Pred->Dep``
      - CB-SEM:       ``L{factor#}_{indicator}``
      - Descriptive:  ``{var}_{stat}``, ``{v1}_vs_{v2}_r`` / ``_p``
    """
    rows: List[Dict[str, str]] = []

    # — PLS-style paths (Pred->Dep) and CB-SEM loadings —
    path_rows: List[Dict[str, str]] = []
    for key in sorted(coefficients):
        if key in p_values:
            path_rows.append({
                "path": key,
                "coefficient": _fmt_coef(coefficients[key]),
                "p": _fmt_p(p_values[key]),
                "stars": _p_stars(p_values[key]),
            })
    if path_rows:
        rows.append({"_type": "section_header", "label": "Path Coefficients"})
        rows.extend(path_rows)

    # — Coefficients without p-values (fit statistics in coef map etc.) —
    extra: List[Dict[str, str]] = []
    for key in sorted(coefficients):
        if key not in p_values:
            extra.append({
                "path": key,
                "coefficient": _fmt_coef(coefficients[key]),
                "p": "",
                "stars": "",
            })
    if extra:
        rows.append({"_type": "section_header", "label": "Additional Estimates"})
        rows.extend(extra)

    # — Orphan p-values (shouldn't happen, but be safe) —
    orphan_p: List[Dict[str, str]] = []
    for key in sorted(p_values):
        if key not in coefficients:
            orphan_p.append({
                "path": key,
                "coefficient": "",
                "p": _fmt_p(p_values[key]),
                "stars": _p_stars(p_values[key]),
            })
    if orphan_p:
        rows.append({"_type": "section_header", "label": "P-values"})
        rows.extend(orphan_p)

    return rows


def _render_markdown_table(
    rows: List[Dict[str, str]],
    caption: str,
) -> str:
    """Render structured rows into a clean APA-style Markdown table.

    Section headers are rendered as bold sub-headings.  Coefficient rows
    use three columns: Path, Estimate, p.
    """
    lines: List[str] = [f"**{caption}**", ""]

    started = False
    for row in rows:
        if row.get("_type") == "section_header":
            if started:
                # close previous table
                lines.append("")
            lines.append(f"**{row['label']}**")
            lines.append("")
            lines.append("| Path | Estimate | *p* |")
            lines.append("| :--- | ---: | ---: |")
            started = True
        else:
            path = row["path"]
            est = row["coefficient"]
            p_val = row["p"]
            stars = row["stars"]
            p_display = f"{p_val}{stars}" if p_val and stars else p_val if p_val else "—"
            lines.append(f"| {path} | {est} | {p_display} |")

    if started:
        lines.append("")
        lines.append(f"*Note.* {_LEGEND}")
        lines.append("")

    return "\n".join(lines)


def format_apa_coefficients(
    result: AnalysisResult,
    title: str = "Table 1",
) -> str:
    """Format the coefficients and p-values from an ``AnalysisResult``
    into an APA 7th edition Markdown table.

    Args:
        result: The analysis result to format.
        title: Table caption (e.g. "Table 1").

    Returns:
        A Markdown string with the path-coefficient table.
    """
    rows = _coefficient_rows(result.coefficients, result.p_values)
    if not rows:
        return f"**{title}**\n\n*(No coefficients to display.)*\n"
    return _render_markdown_table(rows, title)


# ── fit indices table ────────────────────────────────────────────

_FIT_INDEX_LABELS: Dict[str, str] = {
    "CFI": "CFI",
    "RMSEA": "RMSEA",
    "SRMR": "SRMR",
    "chisq": "χ²",
    "df": "df",
    "chisq_pval": "χ² p-value",
}

_FIT_INDEX_ORDER = ["chisq", "df", "chisq_pval", "CFI", "RMSEA", "SRMR"]


def _fit_rows(fit_indices: Dict[str, float]) -> List[Dict[str, str]]:
    """Build named fit-index rows, preferring a canonical order."""
    index_rows: List[Dict[str, str]] = []

    seen = set()
    for key in _FIT_INDEX_ORDER:
        if key in fit_indices:
            label = _FIT_INDEX_LABELS.get(key, key)
            index_rows.append({
                "index": label,
                "value": _fmt_coef(fit_indices[key]),
            })
            seen.add(key)

    for key in sorted(fit_indices):
        if key not in seen:
            index_rows.append({
                "index": _FIT_INDEX_LABELS.get(key, key),
                "value": _fmt_coef(fit_indices[key]),
            })

    return index_rows


def format_fit_indices_table(
    result: AnalysisResult,
    title: str = "Table 2",
) -> str:
    """Format the fit indices from an ``AnalysisResult`` into an APA-style
    Markdown table.

    Args:
        result: The analysis result to format.
        title: Table caption.

    Returns:
        A Markdown string with fit indices.
    """
    rows = _fit_rows(result.fit_indices)
    if not rows:
        return f"**{title}**\n\n*(No fit indices to display.)*\n"

    lines: List[str] = [f"**{title}**", ""]
    lines.append("| Fit Index | Value |")
    lines.append("| :--- | ---: |")
    for row in rows:
        lines.append(f"| {row['index']} | {row['value']} |")
    lines.append("")
    return "\n".join(lines)


# ── full report ──────────────────────────────────────────────────

def format_full_report(
    result: AnalysisResult,
    table1_title: str = "Table 1",
    table2_title: str = "Table 2",
) -> str:
    """Combine both coefficient and fit-index tables into a single
    APA-formatted report.

    Args:
        result: The analysis result.
        table1_title: Caption for the coefficients table.
        table2_title: Caption for the fit-indices table.

    Returns:
        A complete Markdown report string.
    """
    parts: List[str] = []

    if result.status == "error":
        parts.append(f"**Analysis Error**\n\n{result.error_message or 'Unknown error'}\n")
        return "\n".join(parts)

    parts.append(format_apa_coefficients(result, table1_title))
    parts.append(format_fit_indices_table(result, table2_title))

    return "\n".join(parts)
