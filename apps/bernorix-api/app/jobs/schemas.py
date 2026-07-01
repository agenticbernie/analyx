from typing import Any, Literal, Optional

from pydantic import BaseModel, Field

JobStatus = Literal[
    "queued",
    "running",
    "completed",
    "completed_with_warnings",
    "failed_recoverable",
    "failed",
    "cancelled",
]


class Job(BaseModel):
    job_id: str
    job_type: str
    status: JobStatus
    progress_percent: int = 0
    mode: str = "background"
    estimated_time_range: Optional[str] = None
    request_payload: dict[str, Any] = Field(default_factory=dict)
    result_summary: Optional[Any] = None
    result_artifact_key: Optional[str] = None
    error_message: Optional[str] = None
    created_at: str
    updated_at: str
    started_at: Optional[str] = None
    completed_at: Optional[str] = None


class JobEvent(BaseModel):
    id: int
    job_id: str
    timestamp: str
    stage: str
    message: str
    progress_percent: int = 0


class JobAcceptedResponse(BaseModel):
    job_id: str
    status: JobStatus
    mode: str
    estimated_time_range: Optional[str] = None
    status_url: str


class JobUploadAcceptedResponse(JobAcceptedResponse):
    paper_id: str
