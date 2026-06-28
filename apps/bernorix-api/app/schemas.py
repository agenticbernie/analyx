from datetime import datetime
from typing import Dict, List, Literal, Optional

from pydantic import BaseModel, Field

from app.core.schema import (
    AnalysisRequest as CoreAnalysisRequest,
    AnalysisResult as CoreAnalysisResult,
    PathDiagramEdge as CorePathDiagramEdge,
    PathDiagramNode as CorePathDiagramNode,
)


class PathDiagramNodeDTO(BaseModel):
    """API DTO for a path diagram node. Mirrors the core model for JSON serialization."""

    id: str = Field(..., description="Unique identifier for the node")
    label: str = Field(..., description="Human-readable label displayed on the diagram")
    type: Literal["INDEPENDENT", "MEDIATOR", "DEPENDENT", "CONTROL"] = Field(
        ..., description="Role of the variable in the path model"
    )

    @classmethod
    def from_core(cls, node: CorePathDiagramNode) -> "PathDiagramNodeDTO":
        return cls(id=node.id, label=node.label, type=node.type)


class PathDiagramEdgeDTO(BaseModel):
    """API DTO for a path diagram edge. Mirrors the core model for JSON serialization."""

    source_id: str = Field(..., description="ID of the source node")
    target_id: str = Field(..., description="ID of the target node")
    hypothesis_label: str = Field(
        ..., description="Label for the hypothesized relationship (e.g. H1)"
    )

    @classmethod
    def from_core(cls, edge: CorePathDiagramEdge) -> "PathDiagramEdgeDTO":
        return cls(
            source_id=edge.source_id,
            target_id=edge.target_id,
            hypothesis_label=edge.hypothesis_label,
        )


class AnalysisRequestDTO(BaseModel):
    """API DTO for submitting an analysis request. Wraps the core request with API metadata."""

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

    @classmethod
    def from_core(cls, req: CoreAnalysisRequest) -> "AnalysisRequestDTO":
        return cls(
            method=req.method,
            model_syntax=req.model_syntax,
            data_file_path=req.data_file_path,
            options=req.options,
        )

    def to_core(self) -> CoreAnalysisRequest:
        return CoreAnalysisRequest(
            method=self.method,
            model_syntax=self.model_syntax,
            data_file_path=self.data_file_path,
            options=self.options,
        )


class AnalysisResultDTO(BaseModel):
    """API DTO for an analysis result. Wraps the core result with API metadata."""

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

    @classmethod
    def from_core(cls, result: CoreAnalysisResult) -> "AnalysisResultDTO":
        return cls(
            status=result.status,
            coefficients=result.coefficients,
            p_values=result.p_values,
            fit_indices=result.fit_indices,
            error_message=result.error_message,
            execution_time_ms=result.execution_time_ms,
        )

    def to_core(self) -> CoreAnalysisResult:
        return CoreAnalysisResult(
            status=self.status,
            coefficients=self.coefficients,
            p_values=self.p_values,
            fit_indices=self.fit_indices,
            error_message=self.error_message,
            execution_time_ms=self.execution_time_ms,
        )


class AnalysisResponseEnvelope(BaseModel):
    """Top-level API response envelope wrapping an analysis result."""

    request_id: str = Field(..., description="Unique identifier for the request")
    timestamp: datetime = Field(
        default_factory=datetime.utcnow,
        description="ISO-8601 timestamp of the response",
    )
    data: AnalysisResultDTO = Field(..., description="The analysis result payload")
