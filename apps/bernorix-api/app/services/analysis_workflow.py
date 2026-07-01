import re
from typing import List, Literal, Optional

from pydantic import BaseModel, Field

from app.agent.error_analysis import Suggestion, analyze_error, should_retry
from app.core.schema import AnalysisRequest, AnalysisResult
from app.core.sdk import core


class AnalyzeWithRetryRequest(BaseModel):
    method: Literal["pls_sem", "cb_sem", "descriptive"] = Field(
        ..., description="Analysis method (pls_sem, cb_sem, descriptive)"
    )
    model_syntax: str = Field(..., description="Lavaan-style model specification")
    data_file_path: str = Field(..., description="Path to the data file")
    options: dict = Field(default_factory=dict, description="Engine options")
    max_retries: int = Field(default=2, ge=1, le=5, description="Maximum retry attempts")


class AnalyzeWithRetryStep(BaseModel):
    attempt: int = Field(..., description="Attempt number (1-based)")
    result: AnalysisResult = Field(..., description="Engine result for this attempt")
    suggestion: Optional[Suggestion] = Field(
        default=None,
        description="Error suggestion (only on failure)",
    )


class AnalyzeWithRetryResponse(BaseModel):
    success: bool = Field(..., description="Whether the final attempt succeeded")
    total_attempts: int = Field(..., description="Total attempts made")
    steps: List[AnalyzeWithRetryStep] = Field(
        ...,
        description="All attempts with results and suggestions",
    )
    final_result: AnalysisResult = Field(
        ...,
        description="Result from the final attempt",
    )
    final_suggestion: Optional[Suggestion] = Field(
        default=None,
        description="Suggestion if all attempts failed",
    )


def apply_suggestion_to_syntax(syntax: str, suggestion: Suggestion) -> str:
    """Apply a suggestion to the model syntax to produce a corrected version."""
    change = suggestion.suggested_syntax_change
    if "Add covariance" in change:
        cov_match = re.search(r"Add covariance between (\w+) and (\w+)", change)
        if cov_match:
            v1, v2 = cov_match.group(1), cov_match.group(2)
            if v1 not in syntax and v2 not in syntax:
                return syntax
            return syntax.strip() + f"\n{v1} ~~ {v2}"
    if "Remove constant variable" in change:
        rm_match = re.search(r"Remove constant variable (\w+)", change)
        if rm_match:
            var = rm_match.group(1)
            lines = [line for line in syntax.split("\n") if var not in line]
            return "\n".join(lines)
    return syntax


def run_analysis_with_retry(body: AnalyzeWithRetryRequest) -> AnalyzeWithRetryResponse:
    """Execute analysis with the shared retry loop used by HTTP and job handlers."""
    steps: List[AnalyzeWithRetryStep] = []
    current_syntax = body.model_syntax
    retry_count = 0
    last_result: Optional[AnalysisResult] = None
    last_suggestion: Optional[Suggestion] = None

    while retry_count <= body.max_retries:
        req = AnalysisRequest(
            method=body.method,
            model_syntax=current_syntax,
            data_file_path=body.data_file_path,
            options=body.options,
        )
        result = core.run_analysis(req)
        last_result = result

        if result.status == "success":
            steps.append(
                AnalyzeWithRetryStep(
                    attempt=retry_count + 1,
                    result=result,
                )
            )
            return AnalyzeWithRetryResponse(
                success=True,
                total_attempts=retry_count + 1,
                steps=steps,
                final_result=result,
            )

        suggestion = analyze_error(
            error_message=result.error_message or "",
            model_syntax=current_syntax,
            retry_count=retry_count,
        )
        last_suggestion = suggestion

        steps.append(
            AnalyzeWithRetryStep(
                attempt=retry_count + 1,
                result=result,
                suggestion=suggestion,
            )
        )

        if not should_retry(
            result_status=result.status,
            error_message=result.error_message,
            retry_count=retry_count,
            max_retries=body.max_retries,
        ):
            break

        current_syntax = apply_suggestion_to_syntax(current_syntax, suggestion)
        retry_count += 1

    return AnalyzeWithRetryResponse(
        success=False,
        total_attempts=retry_count + 1,
        steps=steps,
        final_result=last_result or AnalysisResult(
            status="error",
            coefficients={},
            p_values={},
            fit_indices={},
            error_message="Analysis did not produce a result.",
            execution_time_ms=0.0,
        ),
        final_suggestion=last_suggestion,
    )
