import uuid
from pathlib import Path

from fastapi import APIRouter, File, HTTPException, UploadFile, status

from app.services.dataset_storage import (
    DATASET_ALLOWED_EXTENSIONS,
    DATASET_MAX_FILE_SIZE,
    DATASET_MAX_FILE_SIZE_MB,
    persist_dataset_for_analysis,
    validate_dataset_filename,
)

router = APIRouter(prefix="/api/v1/files", tags=["files"])

SPREADSHEET_MAGIC = {
    b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1",  # XLS (CFB)
    b"PK\x03\x04",  # XLSX (ZIP)
}


def _validate_content(ext: str, file_bytes: bytes) -> None:
    if len(file_bytes) == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty.",
        )
    sample = file_bytes[:4096]
    if ext in (".xls", ".xlsx"):
        is_valid = any(sample.startswith(magic) for magic in SPREADSHEET_MAGIC)
        if not is_valid:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"File extension '{ext}' does not match the actual content. Upload a valid {ext.upper()} file.",
            )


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
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="PDF upload is no longer supported via the main data upload endpoint. "
            "Upload CSV, XLS, or XLSX datasets for analysis.",
        )

    ext_match = [ext for ext in DATASET_ALLOWED_EXTENSIONS if lower.endswith(ext)]
    if not ext_match:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file type '{Path(filename).suffix}'. "
            f"Upload CSV, XLS, or XLSX datasets for analysis.",
        )
    ext = ext_match[0]

    file_bytes = bytearray()
    while True:
        chunk = await file.read(64 * 1024)
        if not chunk:
            break
        file_bytes.extend(chunk)
        if len(file_bytes) > DATASET_MAX_FILE_SIZE:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=f"File exceeds the {DATASET_MAX_FILE_SIZE_MB} MB limit. "
                f"Uploaded {len(file_bytes)} bytes so far.",
            )

    _validate_content(ext, bytes(file_bytes))

    dataset_id = uuid.uuid4().hex[:12]
    metadata = persist_dataset_for_analysis(dataset_id, validate_dataset_filename(filename), bytes(file_bytes))
    return {
        "file_type": "dataset",
        **metadata,
        "status": "ready",
    }
