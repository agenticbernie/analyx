import uuid

from fastapi import APIRouter, File, HTTPException, UploadFile, status

from app.services.dataset_storage import (
    DATASET_MAX_FILE_SIZE,
    DATASET_MAX_FILE_SIZE_MB,
    get_dataset_metadata,
    get_dataset_preview,
    persist_dataset_for_analysis,
    validate_dataset_filename,
)

router = APIRouter(prefix="/api/v1/datasets", tags=["datasets"])


@router.post("/upload")
async def upload_dataset(file: UploadFile = File(...)) -> dict:
    safe_name = validate_dataset_filename(file.filename or "")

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
    metadata = persist_dataset_for_analysis(dataset_id, safe_name, bytes(file_bytes))
    return metadata


@router.get("/{dataset_id}")
async def get_dataset(dataset_id: str) -> dict:
    metadata = get_dataset_metadata(dataset_id)
    if metadata is None:
        raise HTTPException(status_code=404, detail="Dataset not found.")
    return metadata


@router.get("/{dataset_id}/preview")
async def preview_dataset(dataset_id: str) -> dict:
    return get_dataset_preview(dataset_id)
