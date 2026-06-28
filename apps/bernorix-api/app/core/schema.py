from typing import Dict, Literal, Optional

from pydantic import BaseModel, Field


class PathDiagramNode(BaseModel):
    """A node in a path diagram representing a latent or observed variable."""

    id: str = Field(..., description="Unique identifier for the node")
    label: str = Field(..., description="Human-readable label displayed on the diagram")
    type: Literal["INDEPENDENT", "MEDIATOR", "DEPENDENT", "CONTROL"] = Field(
        ..., description="Role of the variable in the path model"
    )


class PathDiagramEdge(BaseModel):
    """A directed edge in a path diagram representing a hypothesized causal path."""

    source_id: str = Field(..., description="ID of the source node")
    target_id: str = Field(..., description="ID of the target node")
    hypothesis_label: str = Field(
        ..., description="Label for the hypothesized relationship (e.g. H1)"
    )


class AnalysisRequest(BaseModel):
    """Request payload to execute a statistical analysis."""

    method: Literal["pls_sem", "cb_sem", "efa", "cfa", "descriptive"] = Field(
        ..., description="Analysis method to execute"
    )
    model_syntax: str = Field(
        ..., description="Model specification syntax (e.g. lavaan syntax for SEM)"
    )
    data_file_path: str = Field(
        ..., description="Path to the input data file (CSV/parquet)"
    )
    options: Dict[str, object] = Field(
        default_factory=dict,
        description="Additional options passed to the analysis engine",
    )


class AnalysisResult(BaseModel):
    """Result payload returned after executing an analysis."""

    status: Literal["success", "error"] = Field(
        ..., description="Overall execution status"
    )
    coefficients: Dict[str, float] = Field(
        default_factory=dict,
        description="Estimated path coefficients keyed by path label",
    )
    p_values: Dict[str, float] = Field(
        default_factory=dict,
        description="P-values keyed by path label",
    )
    fit_indices: Dict[str, float] = Field(
        default_factory=dict,
        description="Model fit indices (e.g. CFI, RMSEA, SRMR)",
    )
    error_message: Optional[str] = Field(
        default=None, description="Error detail when status is 'error'"
    )
    execution_time_ms: float = Field(
        ..., description="Wall-clock time of the execution in milliseconds"
    )
