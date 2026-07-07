from typing import Dict, List, Literal, Optional

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field

from app.core.preprocessing import MissingValueStrategy
from app.core.reporting import (
    format_apa_coefficients,
    format_fit_indices_table,
    format_full_report,
    interpret_fit_indices,
)
from app.core.schema import (
    AnalysisResult,
    PathDiagramEdge,
    PathDiagramNode,
)
from app.core.sdk import core



router = APIRouter(prefix="/api/v1", tags=["analysis"])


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


class PreprocessingRequest(BaseModel):
    data_file_path: str = Field(..., description="Path to the input data file (CSV/Excel/Parquet)")
    missing_strategy: MissingValueStrategy = Field(
        default=MissingValueStrategy.MEAN_IMPUTATION,
        description="How to handle missing values",
    )
    vif_threshold: float = Field(default=5.0, description="VIF threshold for multicollinearity flagging")


@router.post("/preprocess")
async def preprocess(body: PreprocessingRequest):
    """Load a data file and run the cleaning pipeline.

    Returns a ``PreprocessingReport`` with per-variable diagnostics:
    missing rates, Likert-scale detection, normality (Shapiro-Wilk),
    and multicollinearity (VIF). The cleaned data is **not** returned
    in the JSON — use it to decide how to proceed.
    """
    try:
        return core.preprocess(
            data_file_path=body.data_file_path,
            missing_strategy=body.missing_strategy,
            vif_threshold=body.vif_threshold,
        )
    except (FileNotFoundError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc


class ExportSyntaxRequest(BaseModel):
    model_syntax: str = Field(..., description="Lavaan-style model specification")
    target: Literal["spss", "stata", "amos"] = Field(
        default="spss", description="Target package: spss, stata, or amos"
    )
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
async def export_syntax(body: ExportSyntaxRequest):
    """Generate reproducible syntax for SPSS, Stata, or AMOS.

    The returned ``syntax`` field contains the full program text that
    can be saved to a file and executed in the target statistical
    package.
    """
    try:
        syntax = core.export_syntax(
            model_syntax=body.model_syntax,
            target=body.target,
            data_file_path=body.data_file_path,
            analysis_type=body.analysis_type,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    return ExportSyntaxResponse(
        syntax=syntax,
        target=body.target,
        content_type=_CONTENT_TYPES.get(body.target, "text/plain"),
        filename=f"bernorix_model{_FILE_EXTENSIONS.get(body.target, '.txt')}",
    )


@router.post("/validate-syntax", response_model=SyntaxValidationResponse)
async def validate_syntax(body: SyntaxValidationRequest):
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
async def generate_report(body: ReportRequest):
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
async def validate_diagram(body: PathDiagramValidationRequest):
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






