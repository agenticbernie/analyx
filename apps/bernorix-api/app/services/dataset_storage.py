import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import HTTPException, status

from app.services.r2_client import (
    _R2_ENABLED,
    download_fileobj,
    ensure_bucket,
    upload_fileobj,
)

DATASET_MAX_FILE_SIZE_MB = int(os.getenv("DATASET_MAX_FILE_SIZE_MB", "25"))
DATASET_MAX_FILE_SIZE = DATASET_MAX_FILE_SIZE_MB * 1024 * 1024
DATASET_ALLOWED_EXTENSIONS = {".csv", ".xls", ".xlsx"}
R2_DATASETS_PREFIX = "datasets"
LOCAL_DATASET_ROOT = Path(".bernorix/datasets").resolve()


def dataset_r2_key(dataset_id: str, filename: str) -> str:
    return f"{R2_DATASETS_PREFIX}/{dataset_id}/{filename}"


def dataset_metadata_key(dataset_id: str) -> str:
    return f"{R2_DATASETS_PREFIX}/{dataset_id}/metadata.json"


def validate_dataset_filename(filename: str) -> str:
    safe_name = os.path.basename(filename or "").strip()
    if not safe_name:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Dataset filename is required.",
        )

    ext = Path(safe_name).suffix.lower()
    if ext not in DATASET_ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only CSV, XLS, and XLSX files are accepted.",
        )
    return safe_name


def persist_dataset_for_analysis(dataset_id: str, filename: str, data: bytes) -> dict[str, Any]:
    safe_name = validate_dataset_filename(filename)
    created_at = datetime.now(timezone.utc).isoformat()
    content_type = _content_type_for_filename(safe_name)

    metadata = {
        "dataset_id": dataset_id,
        "filename": safe_name,
        "file_size_bytes": len(data),
        "content_type": content_type,
        "created_at": created_at,
    }

    if _R2_ENABLED:
        if not ensure_bucket():
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Storage unavailable, please retry.",
            )

        object_key = dataset_r2_key(dataset_id, safe_name)
        if not upload_fileobj(data, object_key):
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Dataset upload failed.",
            )
        upload_fileobj(
            json.dumps(
                {
                    **metadata,
                    "storage_backend": "r2",
                    "data_file_path": object_key,
                },
                ensure_ascii=False,
            ).encode("utf-8"),
            dataset_metadata_key(dataset_id),
        )
        return {
            **metadata,
            "storage_backend": "r2",
            "data_file_path": object_key,
        }

    target_dir = LOCAL_DATASET_ROOT / dataset_id
    target_dir.mkdir(parents=True, exist_ok=True)
    local_path = target_dir / safe_name
    local_path.write_bytes(data)
    metadata_payload = {
        **metadata,
        "storage_backend": "local",
        "data_file_path": str(local_path),
    }
    (target_dir / "metadata.json").write_text(
        json.dumps(metadata_payload, ensure_ascii=False),
        encoding="utf-8",
    )
    return metadata_payload


def get_dataset_metadata(dataset_id: str) -> dict[str, Any] | None:
    if _R2_ENABLED:
        raw = download_fileobj(dataset_metadata_key(dataset_id))
        if raw is None:
            return None
        return json.loads(raw.decode("utf-8"))

    metadata_path = LOCAL_DATASET_ROOT / dataset_id / "metadata.json"
    if not metadata_path.exists():
        return None
    return json.loads(metadata_path.read_text(encoding="utf-8"))


def resolve_dataset_to_local_path(storage_backend: str, data_file_path: str) -> tuple[str, bool]:
    if storage_backend == "local":
        if not os.path.exists(data_file_path):
            raise FileNotFoundError(f"Stored dataset not found on disk: {data_file_path}")
        return data_file_path, False

    if storage_backend == "r2":
        raw = download_fileobj(data_file_path)
        if raw is None:
            raise FileNotFoundError(f"Stored dataset not found in R2: {data_file_path}")
        suffix = Path(data_file_path).suffix or ".csv"
        tmp = tempfile.NamedTemporaryFile(delete=False, suffix=suffix)
        tmp.write(raw)
        tmp.close()
        return tmp.name, True

    raise ValueError(f"Unsupported dataset storage backend: {storage_backend}")


def _content_type_for_filename(filename: str) -> str:
    ext = Path(filename).suffix.lower()
    if ext == ".csv":
        return "text/csv"
    if ext == ".xls":
        return "application/vnd.ms-excel"
    return "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
