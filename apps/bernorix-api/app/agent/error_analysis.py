"""Error analysis and suggestion engine for the self-correction loop.

When a statistical engine returns ``status='error'``, the error analyser
inspects the message and the original model syntax to produce a
structured suggestion (e.g. "Add covariance between e1 and e2") that
the LLM can use to retry with a corrected model.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set


@dataclass
class Suggestion:
    """A structured remediation suggestion for an analysis error."""

    title: str = ""
    description: str = ""
    suggested_syntax_change: str = ""
    confidence: float = 0.0


# ── error patterns ──────────────────────────────────────────────

_ERROR_PATTERNS: List[Dict] = [
    {
        "patterns": [
            r"singular",
            r"singular matrix",
            r"LinAlgError",
            r"not invertible",
            r"is singular",
        ],
        "title": "Singular Matrix Detected",
        "description": (
            "The covariance/correlation matrix is singular, likely due to "
            "perfect multicollinearity or a linear dependency among variables."
        ),
        "syntax_template": "Add covariance between {var1} and {var2}",
        "confidence": 0.9,
    },
    {
        "patterns": [
            r"not converg",
            r"failed to converg",
            r"convergence failed",
            r"did not converg",
            r"L-BFGS-B.*converg",
            r"optimization.*failed",
        ],
        "title": "Model Did Not Converge",
        "description": (
            "The optimizer failed to reach a stable solution within the "
            "maximum number of iterations. This often happens when the model "
            "is too complex for the available data or starting values are poor."
        ),
        "syntax_template": "Increase max iterations or simplify model",
        "confidence": 0.85,
    },
    {
        "patterns": [
            r"negative varian",
            r"heywood",
            r"heywood case",
            r"negative error varian",
            r"psi.*negative",
            r"theta.*negative",
        ],
        "title": "Heywood Case (Negative Variance)",
        "description": (
            "An estimated variance is negative, producing an inadmissible "
            "solution. This often indicates a misspecified factor model or "
            "an empirical under-identification."
        ),
        "syntax_template": "Fix factor loading for {var} or add constraint",
        "confidence": 0.9,
    },
    {
        "patterns": [
            r"not enough.*observ",
            r"insufficient.*data",
            r"fewer.*cases",
            r"n < k",
            r"more variables.*observ",
            r"df.*negative",
            r"negative.*d.f",
        ],
        "title": "Insufficient Observations",
        "description": (
            "The model has more parameters than observations or the degrees "
            "of freedom are negative. Reduce model complexity or increase "
            "sample size."
        ),
        "syntax_template": "Reduce the number of paths or combine variables",
        "confidence": 0.95,
    },
    {
        "patterns": [
            r"non-?positive definite",
            r"not positive definite",
            r"covariance.*not.*definite",
            r"matrix.*definite",
        ],
        "title": "Non-Positive Definite Matrix",
        "description": (
            "The covariance matrix is not positive definite, which can "
            "result from linear dependencies, extreme multicollinearity, "
            "or pairwise deletion producing an invalid matrix."
        ),
        "syntax_template": "Remove highly correlated variables or check for linear dependencies",
        "confidence": 0.85,
    },
    {
        "patterns": [
            r"no variance",
            r"zero varian",
            r"constant (variable|column)",
            r"std.*zero",
        ],
        "title": "Zero-Variance Variable",
        "description": (
            "One or more variables have zero variance (all values identical). "
            "These variables provide no information and must be removed."
        ),
        "syntax_template": "Remove constant variable {var} from the model",
        "confidence": 0.95,
    },
    {
        "patterns": [
            r"missing",
            r"nan",
            r"na.*value",
            r"null.*value",
        ],
        "title": "Missing Data Detected",
        "description": (
            "The data contains missing values that may interfere with "
            "the analysis. Run the preprocessing pipeline first."
        ),
        "syntax_template": "Run preprocessing (mean imputation or listwise deletion) before analysis",
        "confidence": 0.8,
    },
    {
        "patterns": [
            r"unbounded",
            r"boundary",
            r"at boundary",
            r"parameter.*bound",
        ],
        "title": "Parameters at Boundary",
        "description": (
            "One or more estimated parameters are at the boundary of the "
            "admissible parameter space (e.g., variance = 0, correlation = 1). "
            "This can indicate a misspecified model."
        ),
        "syntax_template": "Add constraints or re-specify the model",
        "confidence": 0.7,
    },
]


def _extract_variables(error_message: str, model_syntax: str) -> Set[str]:
    """Extract variable names from the error message + model syntax."""
    vars_set: Set[str] = set()
    var_pat = re.compile(r"[A-Za-z_]\w+")

    for candidate in var_pat.findall(error_message):
        if len(candidate) > 1 and not candidate.startswith("e_"):
            vars_set.add(candidate)

    for line in model_syntax.split("\n"):
        for candidate in var_pat.findall(line):
            if len(candidate) > 1:
                vars_set.add(candidate)

    return vars_set


def analyze_error(
    error_message: str,
    model_syntax: str,
    retry_count: int = 0,
) -> Suggestion:
    """Analyse an engine error and produce a structured Suggestion.

    Args:
        error_message: The ``error_message`` field from an error
            ``AnalysisResult``.
        model_syntax: The lavaan-style syntax that was used.
        retry_count: How many times we've already retried (0-based).

    Returns:
        A ``Suggestion`` with remediation text.
    """
    lower_msg = error_message.lower()
    vars_found = _extract_variables(error_message, model_syntax)

    best: Optional[Suggestion] = None

    for entry in _ERROR_PATTERNS:
        for pat in entry["patterns"]:
            if re.search(pat, lower_msg):
                desc = entry["description"]
                syntax_change = entry["syntax_template"]

                if "{var1}" in syntax_change and "{var2}" in syntax_change:
                    var_list = sorted(vars_found)
                    if len(var_list) >= 2:
                        syntax_change = syntax_change.format(
                            var1=var_list[0], var2=var_list[1]
                        )
                    else:
                        syntax_change = "Add covariance between correlated error terms"

                if "{var}" in syntax_change:
                    var_list = sorted(vars_found)
                    if var_list:
                        syntax_change = syntax_change.replace(
                            "{var}", var_list[0]
                        )
                    else:
                        syntax_change = syntax_change.replace(
                            "{var}", "the suspect variable"
                        )

                confidence = entry["confidence"]
                if retry_count > 0:
                    confidence = max(0.3, confidence - retry_count * 0.15)

                suggestion = Suggestion(
                    title=entry["title"],
                    description=desc,
                    suggested_syntax_change=syntax_change,
                    confidence=confidence,
                )

                if best is None or confidence > best.confidence:
                    best = suggestion

    if best is None:
        best = Suggestion(
            title="Unknown Error",
            description=(
                f"The engine returned: {error_message[:200]}. "
                "Consider simplifying the model, checking your data, or "
                "switching to a different analysis method."
            ),
            suggested_syntax_change="Simplify the model or try a different method",
            confidence=0.4,
        )

    if retry_count >= 2:
        best.title = f"[Max Retries] {best.title}"
        best.description += (
            " Maximum retry attempts reached. Please review the model "
            "manually and adjust your specification."
        )
        best.confidence = 0.0

    return best


def should_retry(
    result_status: str,
    error_message: Optional[str],
    retry_count: int,
    max_retries: int = 2,
) -> bool:
    """Determine whether to retry based on result status and retry history."""
    if result_status != "error":
        return False
    if not error_message:
        return False
    if retry_count >= max_retries:
        return False
    return True
