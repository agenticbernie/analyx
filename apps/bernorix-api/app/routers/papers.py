"""PDF upload and ingestion endpoints — backed by Cloudflare R2."""

import json
import logging
import os
import tempfile
import time
import uuid

from fastapi import APIRouter, File, HTTPException, Request, UploadFile, status

from app.services.pdf_parser import parse_pdf
from app.services.paper_ingestion import (
    MAX_FILE_SIZE,
    R2_PAPERS_PREFIX,
    metadata_r2_key,
    pdf_r2_key,
    process_pdf,
    structured_upload_error,
)
from app.services.r2_client import (
    _R2_ENABLED,
    delete_object,
    download_fileobj,
    ensure_bucket,
    list_objects,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1", tags=["papers"])


# ── Dynamic timeout formulas ─────────────────────────────────────

def calc_chunking_timeout(file_size_bytes: int) -> float:
    """Group 2: chunking & embedding timeout.

    Base 60s for ≤0.4 MB. Add 20s per extra 0.1 MB. Cap at 300 s.
    """
    base_sec = 60.0
    threshold = 419_430  # ~0.4 MB
    step = 104_857      # ~0.1 MB
    penalty = 20.0
    max_sec = 300.0
    if file_size_bytes <= threshold:
        return base_sec
    extra = (file_size_bytes - threshold + step - 1) // step
    return min(base_sec + extra * penalty, max_sec)


def _run_processing(
    tmp_path: str,
    filename: str,
    paper_id: str,
    r2_key: str,
    _total_read: int | None = None,
) -> dict:
    # Preserve the router-level monkeypatch seam used by existing tests.
    import app.services.paper_ingestion as ingestion

    ingestion.parse_pdf = parse_pdf
    return process_pdf(
        tmp_path,
        filename,
        paper_id,
        source_path=tmp_path,
        r2_key=r2_key,
        upload_pdf_to_r2=True,
    )

# ── Upload endpoint ─────────────────────────────────────────────

@router.post("/papers/upload")
async def upload_paper(request: Request, file: UploadFile = File(...)) -> dict:
    """Legacy synchronous endpoint. Prefer ``POST /api/v1/jobs/papers/upload``."""
    _t_start = time.monotonic()

    # ── Validation ───────────────────────────────────────────────
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
                detail=structured_upload_error(
                    400,
                    "Only PDF files are accepted.",
                    f"Received: {file.filename}",
            ),
        )

    if _R2_ENABLED and not ensure_bucket():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=structured_upload_error(
                    503,
                    "Storage unavailable, please retry.",
                    "Could not connect to R2 storage backend.",
            ),
        )

    paper_id = uuid.uuid4().hex[:12]

    # ── Stream to temp file ──────────────────────────────────────
    total_read = 0
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".pdf")
    r2_key = pdf_r2_key(paper_id, file.filename) if _R2_ENABLED else ""
    _stream_time = 0.0

    try:
        while True:
            chunk = await file.read(64 * 1024)
            if not chunk:
                break
            total_read += len(chunk)
            if total_read > MAX_FILE_SIZE:
                tmp.close()
                os.unlink(tmp.name)
                raise HTTPException(
                    status_code=413,
                    detail=structured_upload_error(
                        413,
                        f"File exceeds the {MAX_FILE_SIZE // (1024 * 1024)} MB limit.",
                        f"Read {total_read} bytes so far.",
                    ),
                )
            tmp.write(chunk)
        tmp.close()
        _stream_time = time.monotonic() - _t_start

        # ── Calculate dynamic chunking timeout ────────────────────
        chunking_timeout = calc_chunking_timeout(total_read)
        request.state.processing_timeout = chunking_timeout  # for middleware if needed

        # Do not return partial success: the frontend treats HTTP 200 as
        # a usable, indexed paper.
        metadata = _run_processing(
            tmp.name,
            file.filename,
            paper_id,
            r2_key,
        )

        # ── Log timing ───────────────────────────────────────────
        elapsed = time.monotonic() - _t_start
        logger.info(
            "Upload %s: size=%d stream=%.1fs total=%.1fs expected=%.1fs %s",
            paper_id,
            total_read,
            _stream_time,
            elapsed,
            chunking_timeout,
            "",
        )

        from fastapi.responses import JSONResponse
        return JSONResponse(
            content=metadata,
            headers={
                "X-Processing-Timeout": str(round(chunking_timeout, 1)),
                "X-Bernorix-Legacy-Endpoint": "/api/v1/jobs/papers/upload",
            },
        )

    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Unexpected error during paper upload")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=structured_upload_error(
                500,
                "Upload failed.",
                str(exc),
            ),
        )
    finally:
        if os.path.exists(tmp.name):
            os.unlink(tmp.name)


@router.delete("/papers/{paper_id}", status_code=204)
async def delete_paper(paper_id: str):
    """Delete a paper from R2 (if enabled) and the in-memory vector store."""
    return _delete_paper_sync(paper_id)


def _delete_paper_sync(paper_id: str):
    """Delete a paper from R2 (if enabled) and the in-memory vector store."""
    failed_keys = []

    # Remove from R2 if configured.
    if _R2_ENABLED:
        prefix = f"papers/{paper_id}/"
        keys = list_objects(prefix)
        for key in keys:
            if not delete_object(key):
                logger.error("Failed to delete R2 object: %s", key)
                failed_keys.append(key)

    if failed_keys:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=structured_upload_error(
                503,
                "Paper deletion incomplete.",
                f"Failed to delete storage objects: {failed_keys}",
            ),
        )

    # Remove from in-memory vector store (all chunks with matching paper_id).
    from app.services.vector_store import get_store

    store = get_store()
    try:
        chunks_to_delete = store.get_chunks_by_source(paper_id)
        if chunks_to_delete:
            ids_to_delete = [c["id"] for c in chunks_to_delete]
            store._collection.delete(ids=ids_to_delete)
            store._persist_to_r2()
            logger.info(
                "Removed %d chunks for paper_id=%s from vector store",
                len(ids_to_delete), paper_id,
            )
        else:
            logger.info("No chunks found to delete for paper_id=%s", paper_id)
    except Exception as exc:
        logger.exception("Failed to remove chunks for paper_id=%s", paper_id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=structured_upload_error(
                500,
                "Paper deletion incomplete.",
                str(exc),
            ),
        ) from exc

    return None


RESERVED_PAPER_IDS = {"upload", "list", "new", "create"}


@router.get("/papers/{paper_id}")
async def get_paper_metadata(paper_id: str):
    """Retrieve paper metadata from R2 (or return a stub if R2 is off)."""
    return _get_paper_metadata_sync(paper_id)


def _get_paper_metadata_sync(paper_id: str):
    """Retrieve paper metadata from R2 (or return a stub if R2 is off)."""
    if paper_id in RESERVED_PAPER_IDS or not paper_id.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=structured_upload_error(
                400,
                "Invalid paper_id.",
                f"'{paper_id}' is a reserved path segment. "
                "Use POST /api/v1/papers/upload to upload a paper.",
            ),
        )
    if not _R2_ENABLED:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=structured_upload_error(
                404,
                "Paper not found.",
                "R2 storage is not configured. Metadata is not persisted.",
            ),
        )
    raw = download_fileobj(metadata_r2_key(paper_id))
    if raw is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=structured_upload_error(
                404,
                "Paper not found.",
                f"No metadata found for paper_id={paper_id}",
            ),
        )
    return json.loads(raw)


@router.get("/papers")
async def list_papers():
    """List all uploaded papers by scanning R2 metadata objects."""
    return _list_papers_sync()


def _list_papers_sync():
    """List all uploaded papers by scanning R2 metadata objects."""
    if not _R2_ENABLED:
        # When R2 is off, return an empty list — the frontend relies on
        # its own store for paper tracking.
        return {"papers": [], "count": 0}
    prefix = f"{R2_PAPERS_PREFIX}/"
    all_keys = list_objects(prefix)
    metadata_keys = [k for k in all_keys if k.endswith("/metadata.json")]
    papers = []
    for mk in metadata_keys:
        raw = download_fileobj(mk)
        if raw:
            try:
                papers.append(json.loads(raw))
            except json.JSONDecodeError:
                logger.warning("Invalid metadata JSON at %s", mk)
    return {"papers": papers, "count": len(papers)}
