import json
import logging
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from fastapi import HTTPException, status

from app.services.chunker import Chunk, chunk_by_sections
from app.services.pdf_parser import parse_pdf
from app.services.r2_client import (
    _R2_ENABLED,
    download_fileobj,
    ensure_bucket,
    upload_fileobj,
)

logger = logging.getLogger(__name__)

MAX_FILE_SIZE = 10 * 1024 * 1024  # 10 MB
R2_PAPERS_PREFIX = "papers"
LOCAL_JOB_UPLOAD_ROOT = Path("/tmp/bernorix-jobs")


def structured_upload_error(
    status_code: int,
    message: str,
    detail: str | None = None,
) -> dict:
    return {
        "error": True,
        "status_code": status_code,
        "message": message,
        "detail": detail,
    }


def pdf_r2_key(paper_id: str, filename: str) -> str:
    return f"{R2_PAPERS_PREFIX}/{paper_id}/{filename}"


def metadata_r2_key(paper_id: str) -> str:
    return f"{R2_PAPERS_PREFIX}/{paper_id}/metadata.json"


def persist_pdf_for_job(paper_id: str, filename: str, data: bytes) -> tuple[str, str]:
    """Persist an uploaded PDF for later worker processing."""
    safe_name = os.path.basename(filename) or f"{paper_id}.pdf"

    if _R2_ENABLED:
        if not ensure_bucket():
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=structured_upload_error(
                    503,
                    "Storage unavailable, please retry.",
                    "Could not connect to R2 storage backend.",
                ),
            )
        key = pdf_r2_key(paper_id, safe_name)
        if not upload_fileobj(data, key):
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=structured_upload_error(
                    503,
                    "Storage unavailable, please retry.",
                    "R2 upload failed.",
                ),
            )
        return "r2", key

    LOCAL_JOB_UPLOAD_ROOT.mkdir(parents=True, exist_ok=True)
    local_path = LOCAL_JOB_UPLOAD_ROOT / f"{paper_id}-{safe_name}"
    local_path.write_bytes(data)
    return "local", str(local_path)


def load_job_pdf_to_local_path(storage_backend: str, source_ref: str) -> tuple[str, bool]:
    """Return a local file path for the worker and whether it should be deleted."""
    if storage_backend == "r2":
        raw = download_fileobj(source_ref)
        if raw is None:
            raise FileNotFoundError(f"Stored PDF not found in R2: {source_ref}")
        tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".pdf")
        tmp.write(raw)
        tmp.close()
        return tmp.name, True

    if storage_backend == "local":
        if not os.path.exists(source_ref):
            raise FileNotFoundError(f"Stored PDF not found on disk: {source_ref}")
        return source_ref, False

    raise ValueError(f"Unsupported job storage backend: {storage_backend}")


def process_pdf(
    tmp_path: str,
    filename: str,
    paper_id: str,
    source_path: str,
    r2_key: str = "",
    upload_pdf_to_r2: bool = True,
) -> dict:
    """Parse, chunk, index, and persist paper metadata."""
    indexed_source = source_path

    if upload_pdf_to_r2 and _R2_ENABLED:
        target_key = r2_key or pdf_r2_key(paper_id, filename)
        with open(tmp_path, "rb") as handle:
            pdf_bytes = handle.read()
        if not upload_fileobj(pdf_bytes, target_key):
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=structured_upload_error(
                    503,
                    "Storage unavailable, please retry.",
                    "R2 upload failed.",
                ),
            )
        indexed_source = target_key
        logger.info("Uploaded PDF to R2: key=%s size=%d", target_key, len(pdf_bytes))

    try:
        doc = parse_pdf(tmp_path)
    except Exception as exc:
        logger.exception("Failed to parse PDF: %s", filename)
        raise HTTPException(
            status_code=422,
            detail=structured_upload_error(
                422,
                "Failed to parse PDF. The file may be corrupted or scanned.",
                str(exc),
            ),
        ) from exc

    try:
        all_chunks: list[Chunk] = []
        for page in doc.pages:
            text = "\n".join(page.text_blocks)
            all_chunks.extend(
                chunk_by_sections(
                    text,
                    source_file=indexed_source,
                    page_number=page.number,
                    paper_id=paper_id,
                )
            )
        if not all_chunks:
            raise HTTPException(
                status_code=422,
                detail=structured_upload_error(
                    422,
                    "No extractable text was found in this PDF.",
                    "The file may be scanned, image-only, or empty.",
                ),
            )

        from app.services.vector_store import get_store

        vector_store = get_store()
        vector_store.add_chunks(all_chunks)
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Failed to chunk or index PDF: %s", paper_id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=structured_upload_error(
                500,
                "Failed to chunk or index the PDF.",
                str(exc),
            ),
        ) from exc

    metadata = {
        "id": paper_id,
        "title": doc.title or filename,
        "filename": filename,
        "page_count": len(doc.pages),
        "chunksIndexed": len(all_chunks),
        "uploadedAt": datetime.now(timezone.utc).isoformat(),
    }

    if _R2_ENABLED:
        metadata["r2_key"] = r2_key or indexed_source
        meta_ok = upload_fileobj(
            json.dumps(metadata, ensure_ascii=False).encode("utf-8"),
            metadata_r2_key(paper_id),
        )
        if not meta_ok:
            logger.error("Failed to upload metadata to R2 for paper %s", paper_id)

    return metadata
