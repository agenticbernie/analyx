"""AMOS-compatible exporter.

Generates an AMOS Basic program (.amw) and an accompanying VB script
that can be run via the AMOS API.  AMOS .amw files are XML-based; this
exporter produces a minimal structural model with latent variables,
observed indicators, and path constraints.
"""

from __future__ import annotations

import re
import uuid
from typing import Dict, List, Optional, Tuple


# ── helpers ─────────────────────────────────────────────────────


def _parse_syntax(syntax: str) -> Tuple[Dict[str, List[str]], List[str], Dict[str, List[str]]]:
    """Parse lavaan syntax into regression structure, factors, and all vars.

    Lines with ``=~`` define latent variables (factors).
    Lines with ``~`` define regression paths.
    """
    regressions: Dict[str, List[str]] = {}
    factors: Dict[str, List[str]] = {}
    all_vars: set[str] = set()

    for line in syntax.strip().split("\n"):
        line = line.strip()
        if not line or line.startswith("#"):
            continue

        m_lat = re.match(r"^\s*([a-zA-Z_]\w*)\s*=\s*~\s*(.+)$", line)
        if m_lat:
            latent = m_lat.group(1)
            inds = [v.strip() for v in re.split(r"\s*\+\s*", m_lat.group(2))]
            factors[latent] = inds
            all_vars.add(latent)
            all_vars.update(inds)
            continue

        m_reg = re.match(r"^\s*([a-zA-Z_]\w*)\s*~+\s*(.+)$", line)
        if m_reg:
            dep = m_reg.group(1)
            preds = [v.strip() for v in re.split(r"\s*\+\s*", m_reg.group(2))]
            regressions[dep] = preds
            all_vars.add(dep)
            all_vars.update(preds)

    return regressions, sorted(all_vars), factors


def _sanitize(name: str) -> str:
    """AMOS-safe variable name (no whitespace, max 64 chars)."""
    s = re.sub(r"[^a-zA-Z0-9_]", "_", name)[:64]
    if not s or s[0].isdigit():
        s = "v_" + s
    return s


# ── public API ──────────────────────────────────────────────────


def export_amos(
    model_syntax: str,
    analysis_type: str = "sem",
) -> str:
    """Generate an AMOS Basic (.amw) XML program file.

    Args:
        model_syntax: Lavaan-style syntax supporting ``=~`` (latent
            variable) and ``~`` (regression path) specifications.
        analysis_type: ``sem`` for structural equation modeling.

    Returns:
        An XML string compatible with IBM SPSS AMOS (.amw).
    """
    regressions, all_vars, factors = _parse_syntax(model_syntax)
    has_latents = len(factors) > 0

    lines: List[str] = []
    e = "  "

    # ── XML prologue ──
    lines.append('<?xml version="1.0" encoding="UTF-8"?>')
    lines.append(
        '<AmosProject xmlns="http://amosdevelopment.com/schemas/2010/AmosProject">'
    )

    # ── model name ──
    lines.append(f"{e}<Model Name=\"Model1\">")

    # ── variables ──
    lines.append(f'{e * 2}<Variables>')

    # observed variables
    observed: set[str] = set()
    for inds in factors.values():
        observed.update(inds)
    # any variable in regressions that is NOT a latent factor
    for dep, preds in regressions.items():
        if dep not in factors:
            observed.add(dep)
        for p in preds:
            if p not in factors:
                observed.add(p)
    # any variable used anywhere but not a factor
    for v in all_vars:
        if v not in factors:
            observed.add(v)

    for ob in sorted(observed):
        lines.append(f'{e * 3}<Variable name="{_sanitize(ob)}" type="observed" />')

    # latent variables
    for lat in sorted(factors.keys()):
        lines.append(f'{e * 3}<Variable name="{_sanitize(lat)}" type="latent" />')

    lines.append(f'{e * 2}</Variables>')
    lines.append("")

    # ── groups ──
    lines.append(f'{e * 2}<Groups>')
    lines.append(f'{e * 3}<Group name="Default">')

    # ── variables per group ──
    lines.append(f'{e * 4}<Variables>')
    for ob in sorted(observed):
        lines.append(f'{e * 5}<Variable name="{_sanitize(ob)}" />')
    for lat in sorted(factors.keys()):
        lines.append(f'{e * 5}<Variable name="{_sanitize(lat)}" />')
    lines.append(f'{e * 4}</Variables>')

    # ── moments structure ──
    lines.append(f'{e * 4}<Data>')
    lines.append(f'{e * 5}<Moments>')
    lines.append(f'{e * 6}<Structure type="covariance" />')
    lines.append(f'{e * 5}</Moments>')
    lines.append(f'{e * 4}</Data>')

    # ── model specification ──
    lines.append(f'{e * 4}<ModelSpecification>')

    # factor loadings (latent → indicator)
    for lat, inds in factors.items():
        for ind in inds:
            lines.append(
                f'{e * 5}<Edge from="{_sanitize(lat)}" to="{_sanitize(ind)}" '
                f'label="l_{_sanitize(lat)}_{_sanitize(ind)}" />'
            )

    # regression paths
    for dep, preds in regressions.items():
        for pred in preds:
            lines.append(
                f'{e * 5}<Edge from="{_sanitize(pred)}" to="{_sanitize(dep)}" '
                f'label="b_{_sanitize(pred)}_{_sanitize(dep)}" />'
            )

    # error terms for endogenous observed variables
    for ob in sorted(observed):
        eterm = f"e_{_sanitize(ob)}"
        lines.append(
            f'{e * 5}<Edge from="{eterm}" to="{_sanitize(ob)}" '
            f'label="1" fixed="true" />'
        )

    # error terms for latent factors
    for lat in sorted(factors.keys()):
        eterm = f"e_{_sanitize(lat)}"
        lines.append(
            f'{e * 5}<Edge from="{eterm}" to="{_sanitize(lat)}" '
            f'label="1" fixed="true" />'
        )

    lines.append(f'{e * 4}</ModelSpecification>')

    # ── estimation ──
    lines.append(f'{e * 4}<Estimation>')
    lines.append(f'{e * 5}<Algorithm method="ML" />')
    lines.append(f'{e * 5}<Output>')
    lines.append(f'{e * 6}<ModificationIndices threshold="4" />')
    lines.append(f'{e * 6}<StandardizedEstimates />')
    lines.append(f'{e * 5}</Output>')
    lines.append(f'{e * 4}</Estimation>')

    lines.append(f'{e * 3}</Group>')
    lines.append(f'{e * 2}</Groups>')
    lines.append(f"{e}</Model>")
    lines.append("</AmosProject>")
    lines.append("")

    # ── VB script appendix ──
    lines.append("' ----- AMOS VB Script (paste into AMOS Tools > Run Script) -----")
    lines.append("' This script loads the model above and runs the analysis.")
    lines.append("Dim Sem As New AmosEngine")
    lines.append("Call Sem.ModelFile(\"model.amw\")")
    lines.append("Call Sem.DataFile(\"data.sav\")")
    lines.append("Call Sem.Bootstrap(5000)")
    lines.append("Call Sem.Output(\"output\")")
    lines.append("Call Sem.FitModel()")
    lines.append("Call Sem.Dispose()")

    return "\n".join(lines)
