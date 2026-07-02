import uuid

from fastapi import APIRouter, File, HTTPException, UploadFile, status

from app.jobs import get_job_store
from app.jobs.schemas import JobUploadAcceptedResponse
from app.services.dataset_storage import (
    DATASET_ALLOWED_EXTENSIONS,
    DATASET_MAX_FILE_SIZE,
    DATASET_MAX_FILE_SIZE_MB,
    persist_dataset_for_analysis,
    validate_dataset_filename,
)
from app.services.paper_ingestion import MAX_FILE_SIZE, persist_pdf_for_job

router = APIRouter(prefix="/api/v1/files", tags=["files"])


@router.post("/upload")
async def upload_research_file(file: UploadFile = File(...)) -> dict:
    if not file.filename:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="File name is required.",
        )

    filename = file.filename.strip()
    lower = filename.lower()

    if lower.endswith(".pdf"):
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
        storage_backend, source_ref = persist_pdf_for_job(paper_id, filename, bytes(file_bytes))
        store = get_job_store()
        job = store.create_job(
            "paper_ingestion",
            {
                "paper_id": paper_id,
                "filename": filename,
                "storage_backend": storage_backend,
                "source_ref": source_ref,
                "file_size_bytes": len(file_bytes),
            },
            estimated_time_range="2-5 minutes",
        )
        return {
            "file_type": "paper",
            "paper_id": paper_id,
            "job_id": job.job_id,
            "filename": filename,
            "status": "queued",
            "estimated_time_range": job.estimated_time_range,
        }

    if any(lower.endswith(ext) for ext in DATASET_ALLOWED_EXTENSIONS):
        file_bytes = bytearray()
        while True:
            chunk = await file.read(64 * 1024)
            if not chunk:
                break
            file_bytes.extend(chunk)
            if len(file_bytes) > DATASET_MAX_FILE_SIZE:
                raise HTTPException(
                    status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                    detail=f"File exceeds the {DATASET_MAX_FILE_SIZE_MB} MB limit.",
                )

        dataset_id = uuid.uuid4().hex[:12]
        metadata = persist_dataset_for_analysis(dataset_id, validate_dataset_filename(filename), bytes(file_bytes))
        return {
            "file_type": "dataset",
            **metadata,
            "status": "ready",
        }

    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail="Unsupported file type. Upload PDF, CSV, XLS, or XLSX.",
    )
