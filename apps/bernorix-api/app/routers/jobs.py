import uuid

from fastapi import APIRouter, File, HTTPException, UploadFile, status

from app.jobs import get_job_store
from app.jobs.schemas import JobAcceptedResponse, JobUploadAcceptedResponse
from app.jobs.tasks import read_job_result_payload
from app.jobs.store import TERMINAL_JOB_STATUSES
from app.routers.agent import ExtractDiagramRequest
from app.services.analysis_workflow import AnalyzeWithRetryRequest
from app.services.paper_ingestion import MAX_FILE_SIZE, persist_pdf_for_job
from app.core.schema import AnalysisRequest

router = APIRouter(prefix="/api/v1/jobs", tags=["jobs"])

ESTIMATED_RANGES = {
    "extract_diagram": "2-5 minutes",
    "analyze": "30-120 seconds",
    "analyze_with_retry": "1-3 minutes",
    "paper_ingestion": "2-5 minutes",
}


def _accepted(job_id: str, estimated_time_range: str | None) -> JobAcceptedResponse:
    return JobAcceptedResponse(
        job_id=job_id,
        status="queued",
        mode="background",
        estimated_time_range=estimated_time_range,
        status_url=f"/api/v1/jobs/{job_id}",
    )


@router.post("/extract-diagram", response_model=JobAcceptedResponse)
async def create_extract_diagram_job(body: ExtractDiagramRequest):
    store = get_job_store()
    job = store.create_job(
        "extract_diagram",
        body.model_dump(mode="json"),
        estimated_time_range=ESTIMATED_RANGES["extract_diagram"],
    )
    return _accepted(job.job_id, job.estimated_time_range)


@router.post("/analyze", response_model=JobAcceptedResponse)
async def create_analyze_job(body: AnalysisRequest):
    store = get_job_store()
    job = store.create_job(
        "analyze",
        body.model_dump(mode="json"),
        estimated_time_range=ESTIMATED_RANGES["analyze"],
    )
    return _accepted(job.job_id, job.estimated_time_range)


@router.post("/analyze-with-retry", response_model=JobAcceptedResponse)
async def create_analyze_with_retry_job(body: AnalyzeWithRetryRequest):
    store = get_job_store()
    job = store.create_job(
        "analyze_with_retry",
        body.model_dump(mode="json"),
        estimated_time_range=ESTIMATED_RANGES["analyze_with_retry"],
    )
    return _accepted(job.job_id, job.estimated_time_range)


@router.post("/papers/upload", response_model=JobUploadAcceptedResponse)
async def create_paper_upload_job(file: UploadFile = File(...)):
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only PDF files are accepted.",
        )

    file_bytes = bytearray()
    while True:
        chunk = await file.read(64 * 1024)
        if not chunk:
            break
        file_bytes.extend(chunk)
        if len(file_bytes) > MAX_FILE_SIZE:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=f"File exceeds the {MAX_FILE_SIZE // (1024 * 1024)} MB limit.",
            )

    paper_id = uuid.uuid4().hex[:12]
    storage_backend, source_ref = persist_pdf_for_job(paper_id, file.filename, bytes(file_bytes))

    store = get_job_store()
    job = store.create_job(
        "paper_ingestion",
        {
            "paper_id": paper_id,
            "filename": file.filename,
            "storage_backend": storage_backend,
            "source_ref": source_ref,
            "file_size_bytes": len(file_bytes),
        },
        estimated_time_range=ESTIMATED_RANGES["paper_ingestion"],
    )
    return JobUploadAcceptedResponse(
        paper_id=paper_id,
        job_id=job.job_id,
        status="queued",
        mode="background",
        estimated_time_range=job.estimated_time_range,
        status_url=f"/api/v1/jobs/{job.job_id}",
    )


@router.get("/{job_id}")
async def get_job(job_id: str):
    store = get_job_store()
    job = store.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found.")
    return job


@router.get("/{job_id}/events")
async def get_job_events(job_id: str):
    store = get_job_store()
    job = store.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found.")
    return store.get_events(job_id)


@router.get("/{job_id}/result")
async def get_job_result(job_id: str):
    store = get_job_store()
    job = store.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found.")

    if job.status not in TERMINAL_JOB_STATUSES:
        return {
            "job_id": job.job_id,
            "status": job.status,
            "progress_percent": job.progress_percent,
            "result": None,
        }

    result_payload = read_job_result_payload(job)
    return {
        "job_id": job.job_id,
        "status": job.status,
        "progress_percent": job.progress_percent,
        "result": result_payload,
        "artifact_key": job.result_artifact_key,
    }


@router.post("/{job_id}/cancel")
async def cancel_job(job_id: str):
    store = get_job_store()
    cancelled = store.cancel_job(job_id)
    if cancelled:
        store.append_event(job_id, "cancelled", "Job cancelled before execution.", 0)
    return {"job_id": job_id, "cancelled": cancelled}
