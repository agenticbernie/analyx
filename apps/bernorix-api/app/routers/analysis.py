import logging
import re
from typing import Dict, List, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.core.preprocessing import MissingValueStrategy
from app.core.reporting import (
    format_apa_coefficients,
    format_fit_indices_table,
    format_full_report,
    interpret_fit_indices,
)
from app.core.schema import (
    AnalysisRequest,
    AnalysisResult,
    PathDiagramEdge,
    PathDiagramNode,
)
from app.agent import (
    Citation,
    Suggestion,
    analyze_error,
    get_tracker,
    parse_citations,
    should_retry,
    strip_citation_markers,
)
from app.core.sdk import core
from app.agent import (
    EXTRACT_PATH_DIAGRAM,
    SYSTEM_PROMPT,
    build_agent_prompt,
    extract_diagram_from_response,
)
from app.agent.orchestrator import call_llm

router = APIRouter(prefix="/api/v1", tags=["analysis"])


class AnalyzeWithRetryRequest(BaseModel):
    method: str = Field(..., description="Analysis method (pls_sem, cb_sem, etc.)")
    model_syntax: str = Field(..., description="Lavaan-style model specification")
    data_file_path: str = Field(..., description="Path to the data file")
    options: dict = Field(default_factory=dict, description="Engine options")
    max_retries: int = Field(default=2, ge=1, le=5, description="Maximum retry attempts")


class AnalyzeWithRetryStep(BaseModel):
    attempt: int = Field(..., description="Attempt number (1-based)")
    result: AnalysisResult = Field(..., description="Engine result for this attempt")
    suggestion: Optional[Suggestion] = Field(default=None, description="Error suggestion (only on failure)")


class AnalyzeWithRetryResponse(BaseModel):
    success: bool = Field(..., description="Whether the final attempt succeeded")
    total_attempts: int = Field(..., description="Total attempts made")
    steps: List[AnalyzeWithRetryStep] = Field(..., description="All attempts with results and suggestions")
    final_result: AnalysisResult = Field(..., description="Result from the final attempt")
    final_suggestion: Optional[Suggestion] = Field(default=None, description="Suggestion if all attempts failed")


@router.post("/analyze/with-retry", response_model=AnalyzeWithRetryResponse)
def analyze_with_retry(body: AnalyzeWithRetryRequest):
    """Execute analysis with automatic self-correction loop.

    Runs the analysis engine. If the result is an error, analyses the
    error, generates a remediation suggestion, and retries with a
    corrected model (up to ``max_retries`` times).
    """
    from app.core.schema import AnalysisRequest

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
            steps.append(AnalyzeWithRetryStep(
                attempt=retry_count + 1,
                result=result,
            ))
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

        steps.append(AnalyzeWithRetryStep(
            attempt=retry_count + 1,
            result=result,
            suggestion=suggestion,
        ))

        if not should_retry(
            result_status=result.status,
            error_message=result.error_message,
            retry_count=retry_count,
            max_retries=body.max_retries,
        ):
            break

        current_syntax = _apply_suggestion(current_syntax, suggestion)
        retry_count += 1

    return AnalyzeWithRetryResponse(
        success=False,
        total_attempts=retry_count + 1,
        steps=steps,
        final_result=last_result,
        final_suggestion=last_suggestion,
    )


def _apply_suggestion(syntax: str, suggestion: Suggestion) -> str:
    """Apply a suggestion to the model syntax to produce a corrected version.

    For covariance suggestions, appends a ``~~`` line. For Heywood/
    simplification suggestions, appends a comment so the LLM can adjust.
    """
    change = suggestion.suggested_syntax_change
    if "Add covariance" in change:
        cov_match = re.search(
            r"Add covariance between (\w+) and (\w+)", change
        )
        if cov_match:
            v1, v2 = cov_match.group(1), cov_match.group(2)
            if v1 not in syntax and v2 not in syntax:
                return syntax
            return syntax.strip() + f"\n{v1} ~~ {v2}"
    if "Remove constant variable" in change:
        rm_match = re.search(r"Remove constant variable (\w+)", change)
        if rm_match:
            var = rm_match.group(1)
            lines = [
                l for l in syntax.split("\n")
                if var not in l
            ]
            return "\n".join(lines)
    return syntax


class SyntaxValidationRequest(BaseModel):
    syntax: str = Field(..., description="lavaan/R-style model syntax to validate")


class SyntaxValidationResponse(BaseModel):
    valid: bool = Field(..., description="Whether the syntax is well-formed")
    message: str = Field(default="", description="Human-readable validation detail")


class PathDiagramValidationRequest(BaseModel):
    nodes: List[PathDiagramNode] = Field(
        ..., description="List of nodes in the path diagram"
    )
    edges: List[PathDiagramEdge] = Field(
        ..., description="List of directed edges in the path diagram"
    )


class PathDiagramValidationResponse(BaseModel):
    valid: bool = Field(..., description="Whether the diagram forms a valid DAG")
    message: str = Field(default="", description="Validation detail")
    node_count: int = Field(default=0, description="Number of nodes")
    edge_count: int = Field(default=0, description="Number of edges")


class ExtractDiagramRequest(BaseModel):
    context: str = Field(..., description="Paper context text to extract diagram from")
    paper_id: str = Field(default="", description="Optional paper ID for logging")


@router.post("/agent/extract-diagram")
def extract_diagram(body: ExtractDiagramRequest):
    """Extract a path diagram from paper context using the LLM.

    Accepts paper context text, calls the LLM with the
    ``extract_path_diagram`` tool, and returns validated
    Abstract Logic JSON (nodes + edges).

    If extraction fails, returns an empty diagram with a
    ``warning`` field so the frontend never sees an HTTP error.
    """
    logger = logging.getLogger(__name__)
    prompt = build_agent_prompt(
        rag_context=body.context,
        user_query=(
            "Extract a conceptual path diagram from the literature above. "
            "Output ONLY the Abstract Logic JSON (nodes with roles and edges "
            "with hypothesis labels). Never output x/y coordinates."
        ),
    )
    messages: List[Dict[str, str]] = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": prompt},
    ]

    try:
        response, _log = call_llm(messages, tools=[EXTRACT_PATH_DIAGRAM])
        diagram, error = extract_diagram_from_response(response)

        if error:
            logger.warning("Diagram extraction returned error: %s", error)
            return {
                "nodes": [],
                "edges": [],
                "warning": f"AI extraction failed: {error}. Add variables manually.",
            }

        return diagram
    except Exception as exc:
        logger.exception("Diagram extraction raised exception")
        return {
            "nodes": [],
            "edges": [],
            "warning": f"AI extraction unavailable: {exc}. Add variables manually.",
        }


class PreprocessingRequest(BaseModel):
    data_file_path: str = Field(..., description="Path to the input data file (CSV/Excel/Parquet)")
    missing_strategy: MissingValueStrategy = Field(
        default=MissingValueStrategy.MEAN_IMPUTATION,
        description="How to handle missing values",
    )
    vif_threshold: float = Field(default=5.0, description="VIF threshold for multicollinearity flagging")


@router.post("/preprocess")
def preprocess(body: PreprocessingRequest):
    """Load a data file and run the cleaning pipeline.

    Returns a ``PreprocessingReport`` with per-variable diagnostics:
    missing rates, Likert-scale detection, normality (Shapiro-Wilk),
    and multicollinearity (VIF). The cleaned data is **not** returned
    in the JSON — use it to decide how to proceed.
    """
    report = core.preprocess(
        data_file_path=body.data_file_path,
        missing_strategy=body.missing_strategy,
        vif_threshold=body.vif_threshold,
    )
    return report


class ExportSyntaxRequest(BaseModel):
    model_syntax: str = Field(..., description="Lavaan-style model specification")
    target: str = Field(default="spss", description="Target package: spss, stata, or amos")
    data_file_path: str = Field(default="data.csv", description="Data file path for generated syntax")
    analysis_type: str = Field(default="regression", description="Analysis type: regression, factor, or reliability")


class ExportSyntaxResponse(BaseModel):
    syntax: str = Field(..., description="Generated syntax string")
    target: str = Field(..., description="Target package")
    content_type: str = Field(..., description="MIME type for download")
    filename: str = Field(..., description="Suggested filename")


_CONTENT_TYPES = {
    "spss": "application/x-spss-syntax",
    "stata": "text/x-stata-syntax",
    "amos": "application/xml",
}
_FILE_EXTENSIONS = {
    "spss": ".sps",
    "stata": ".do",
    "amos": ".amw",
}


@router.post("/export/syntax", response_model=ExportSyntaxResponse)
def export_syntax(body: ExportSyntaxRequest):
    """Generate reproducible syntax for SPSS, Stata, or AMOS.

    The returned ``syntax`` field contains the full program text that
    can be saved to a file and executed in the target statistical
    package.
    """
    syntax = core.export_syntax(
        model_syntax=body.model_syntax,
        target=body.target,
        data_file_path=body.data_file_path,
        analysis_type=body.analysis_type,
    )
    return ExportSyntaxResponse(
        syntax=syntax,
        target=body.target,
        content_type=_CONTENT_TYPES.get(body.target, "text/plain"),
        filename=f"bernorix_model{_FILE_EXTENSIONS.get(body.target, '.txt')}",
    )


@router.post("/analyze", response_model=AnalysisResult)
def analyze(request: AnalysisRequest):
    """Execute a statistical analysis.

    Accepts an AnalysisRequest with the method, model syntax, and
    data file path. Dispatches to the appropriate engine via
    ``AnalyxCore.run_analysis()`` and returns the structured result.
    """
    return core.run_analysis(request)


@router.post("/validate-syntax", response_model=SyntaxValidationResponse)
def validate_syntax(body: SyntaxValidationRequest):
    """Validate lavaan/R-style model syntax.

    Checks that the syntax string conforms to expected patterns
    (regression ``~``, latent variable ``=~``, covariance ``~~``).
    """
    valid = core.validate_syntax(body.syntax)
    if valid:
        return SyntaxValidationResponse(valid=True, message="Syntax is well-formed")
    return SyntaxValidationResponse(
        valid=False,
        message="Syntax contains unrecognised lines. "
        "Expected patterns: 'DV ~ IV1 + IV2', 'F1 =~ ind1 + ind2', 'v1 ~~ v2'.",
    )


class ReportRequest(BaseModel):
    coefficients: Dict[str, float] = Field(default_factory=dict, description="Path coefficients")
    p_values: Dict[str, float] = Field(default_factory=dict, description="P-values")
    fit_indices: Dict[str, float] = Field(default_factory=dict, description="Fit indices")
    status: str = Field(default="success", description="Analysis status")
    error_message: Optional[str] = Field(default=None, description="Error detail")
    table1_title: str = Field(default="Table 1", description="Caption for coefficients table")
    table2_title: str = Field(default="Table 2", description="Caption for fit-indices table")
    include_interpretation: bool = Field(default=True, description="Append interpretation text")


class ReportResponse(BaseModel):
    coefficients_table: str = Field(..., description="APA-formatted coefficients Markdown table")
    fit_indices_table: str = Field(..., description="APA-formatted fit-indices Markdown table")
    full_report: str = Field(..., description="Combined APA-formatted report")
    interpretation: str = Field(default="", description="Template-based fit interpretation text")


@router.post("/report", response_model=ReportResponse)
def generate_report(body: ReportRequest):
    """Generate APA 7th edition formatted reports from analysis results.

    Produces Markdown tables for coefficients and fit indices, plus
    a template-based interpretation narrative for SEM fit indices.
    """
    result = AnalysisResult(
        status=body.status,
        coefficients=body.coefficients,
        p_values=body.p_values,
        fit_indices=body.fit_indices,
        error_message=body.error_message,
        execution_time_ms=0.0,
    )

    coef_table = format_apa_coefficients(result, title=body.table1_title)
    fit_table = format_fit_indices_table(result, title=body.table2_title)
    full = format_full_report(result, table1_title=body.table1_title, table2_title=body.table2_title)

    interpretation = ""
    if body.include_interpretation and body.status == "success":
        interpretation = interpret_fit_indices(result.fit_indices)

    return ReportResponse(
        coefficients_table=coef_table,
        fit_indices_table=fit_table,
        full_report=full,
        interpretation=interpretation,
    )


@router.post("/diagram/validate", response_model=PathDiagramValidationResponse)
def validate_diagram(body: PathDiagramValidationRequest):
    """Validate that a path diagram forms a valid Directed Acyclic Graph (DAG).

    Uses networkx to detect cycles. A valid path diagram must have no
    cycles (no feedback loops).
    """
    import networkx as nx

    if not body.nodes:
        return PathDiagramValidationResponse(
            valid=False,
            message="Diagram must contain at least one node",
            node_count=0,
            edge_count=0,
        )

    node_ids = {n.id for n in body.nodes}
    edge_node_ids = set()
    for e in body.edges:
        edge_node_ids.add(e.source_id)
        edge_node_ids.add(e.target_id)

    orphan_edges = edge_node_ids - node_ids
    if orphan_edges:
        return PathDiagramValidationResponse(
            valid=False,
            message=f"Edges reference unknown node IDs: {orphan_edges}",
            node_count=len(body.nodes),
            edge_count=len(body.edges),
        )

    G = nx.DiGraph()
    G.add_nodes_from(n.id for n in body.nodes)
    G.add_edges_from((e.source_id, e.target_id) for e in body.edges)

    try:
        cycle = nx.find_cycle(G)
        cycle_str = " -> ".join(u for u, v in cycle[:5])
        return PathDiagramValidationResponse(
            valid=False,
            message=f"Cycle detected: {cycle_str}... Path diagrams must be acyclic",
            node_count=G.number_of_nodes(),
            edge_count=G.number_of_edges(),
        )
    except nx.NetworkXNoCycle:
        return PathDiagramValidationResponse(
            valid=True,
            message="Diagram is a valid DAG (no cycles detected)",
            node_count=G.number_of_nodes(),
            edge_count=G.number_of_edges(),
        )


class RecordProvenanceRequest(BaseModel):
    claim: str = Field(..., description="The extracted variable/hypothesis/statement text")
    claim_type: str = Field(default="statement", description="Type: variable, hypothesis, or statement")
    citations: List[dict] = Field(default_factory=list, description="List of {source_file, page_number} dicts")


class ProvenanceResponse(BaseModel):
    claim: str = Field(..., description="The claim text")
    claim_type: str = Field(..., description="Type of claim")
    citations: List[dict] = Field(default_factory=list, description="Supporting citations")
    is_ai_synthesized: bool = Field(..., description="True if no supporting citations")


class ProvenanceBatchResponse(BaseModel):
    entries: List[ProvenanceResponse] = Field(..., description="All provenance entries")
    ai_synthesized_count: int = Field(..., description="Number of AI-synthesized claims")
    cited_count: int = Field(..., description="Number of cited claims")


@router.post("/integrity/provenance", response_model=ProvenanceBatchResponse)
def get_provenance():
    """Return all citation provenance records for the current session.

    Used by the frontend Integrity Mode to highlight which claims are
    backed by citations and which are AI-synthesized.
    """
    tracker = get_tracker()
    entries = [
        ProvenanceResponse(
            claim=e.claim,
            claim_type=e.claim_type,
            citations=[
                {"source_file": c.source_file, "page_number": c.page_number}
                for c in e.citations
            ],
            is_ai_synthesized=e.is_ai_synthesized,
        )
        for e in tracker.to_dict()
    ]
    return ProvenanceBatchResponse(
        entries=entries,
        ai_synthesized_count=len(tracker.ai_synthesized()),
        cited_count=len(tracker.all_cited()),
    )


class ParseCitationsRequest(BaseModel):
    text: str = Field(..., description="Text that may contain [Citation: ...] markers")


class ParseCitationsResponse(BaseModel):
    clean_text: str = Field(..., description="Text with citation markers removed")
    citations: List[dict] = Field(default_factory=list, description="Extracted citations")


@router.post("/integrity/parse-citations", response_model=ParseCitationsResponse)
def parse_citations_endpoint(body: ParseCitationsRequest):
    """Strip citation markers from text and return extracted citations.

    Useful for the frontend to parse assistant responses and determine
    which parts are cited vs. AI-synthesized.
    """
    citations = parse_citations(body.text)
    clean = strip_citation_markers(body.text)
    return ParseCitationsResponse(
        clean_text=clean,
        citations=[
            {"source_file": c.source_file, "page_number": c.page_number}
            for c in citations
        ],
    )
