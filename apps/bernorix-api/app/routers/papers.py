"""PDF upload and ingestion endpoints — backed by Cloudflare R2."""

import json
import logging
import os
import tempfile
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, File, HTTPException, Request, UploadFile, status

from app.services.chunker import Chunk, chunk_by_sections
from app.services.pdf_parser import parse_pdf
from app.services.r2_client import (
    _R2_ENABLED,
    delete_object,
    download_fileobj,
    ensure_bucket,
    list_objects,
    upload_fileobj,
)
from app.services.vector_store import get_store

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1", tags=["papers"])

MAX_FILE_SIZE = 10 * 1024 * 1024  # 10 MB
_R2_PAPERS_PREFIX = "papers"


def _structured_error(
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


def _pdf_r2_key(paper_id: str, filename: str) -> str:
    return f"{_R2_PAPERS_PREFIX}/{paper_id}/{filename}"


def _metadata_r2_key(paper_id: str) -> str:
    return f"{_R2_PAPERS_PREFIX}/{paper_id}/metadata.json"


@router.post("/papers/upload")
async def upload_paper(request: Request, file: UploadFile = File(...)) -> dict:
    """Upload a PDF to R2, parse it, chunk it, and index into the vector store.

    The PDF file is streamed to a temporary file for parsing, then
    uploaded to R2 for persistent storage. The temp file is removed
    after processing.
    """
    # ── Validation ───────────────────────────────────────────────
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=_structured_error(
                400,
                "Only PDF files are accepted.",
                f"Received: {file.filename}",
            ),
        )

    # When R2 is configured, check bucket health before accepting uploads.
    if _R2_ENABLED and not ensure_bucket():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=_structured_error(
                503,
                "Storage unavailable, please retry.",
                "Could not connect to R2 storage backend.",
            ),
        )

    paper_id = uuid.uuid4().hex[:12]

    # ── Stream to temp file (avoid OOM on 512 MB Render containers) ─
    total_read = 0
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".pdf")
    r2_key = ""
    try:
        while True:
            chunk = await file.read(64 * 1024)  # 64 KB
            if not chunk:
                break
            total_read += len(chunk)
            if total_read > MAX_FILE_SIZE:
                tmp.close()
                os.unlink(tmp.name)
                raise HTTPException(
                    status_code=413,
                    detail=_structured_error(
                        413,
                        f"File exceeds the {MAX_FILE_SIZE // (1024 * 1024)} MB limit.",
                        f"Read {total_read} bytes so far.",
                    ),
                )
            tmp.write(chunk)
        tmp.close()

        source_path = tmp.name

        # ── Upload PDF to R2 (skip if R2 not configured) ─────────
        if _R2_ENABLED:
            r2_key = _pdf_r2_key(paper_id, file.filename)
            with open(tmp.name, "rb") as f:
                pdf_bytes = f.read()

            if not upload_fileobj(pdf_bytes, r2_key):
                os.unlink(tmp.name)
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail=_structured_error(
                        503,
                        "Storage unavailable, please retry.",
                        "R2 upload failed.",
                    ),
                )
            logger.info("Uploaded PDF to R2: key=%s size=%d", r2_key, total_read)
            source_path = r2_key  # use R2 key as chunk source identifier

        # ── Parse PDF from temp file ─────────────────────────────
        try:
            doc = parse_pdf(tmp.name)
        except Exception as exc:
            logger.exception("Failed to parse PDF: %s", file.filename)
            os.unlink(tmp.name)
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=_structured_error(
                    422,
                    "Failed to parse PDF. The file may be corrupted or scanned.",
                    str(exc),
                ),
            )

        # ── Chunk & index ────────────────────────────────────────
        try:
            all_chunks: list[Chunk] = []
            for page in doc.pages:
                text = "\n".join(page.text_blocks)
                all_chunks.extend(
                    chunk_by_sections(
                        text,
                        source_file=source_path,
                        page_number=page.number,
                    )
                )

            vector_store = get_store()
            vector_store.add_chunks(all_chunks)
        except Exception as exc:
            logger.exception("Failed to chunk or index PDF: %s", paper_id)
            os.unlink(tmp.name)
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=_structured_error(
                    500,
                    "Failed to chunk or index the PDF.",
                    str(exc),
                ),
            )

        # ── Build response metadata ──────────────────────────────
        metadata = {
            "id": paper_id,
            "title": doc.title or file.filename,
            "filename": file.filename,
            "page_count": len(doc.pages),
            "chunksIndexed": len(all_chunks),
            "uploadedAt": datetime.now(timezone.utc).isoformat(),
        }
        if _R2_ENABLED:
            metadata["r2_key"] = r2_key
            meta_ok = upload_fileobj(
                json.dumps(metadata, ensure_ascii=False).encode("utf-8"),
                _metadata_r2_key(paper_id),
            )
            if not meta_ok:
                logger.error("Failed to upload metadata to R2 for paper %s", paper_id)

        return metadata

    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Unexpected error during paper upload")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=_structured_error(
                500,
                "Upload failed.",
                str(exc),
            ),
        )
    finally:
        if os.path.exists(tmp.name):
            os.unlink(tmp.name)


@router.delete("/papers/{paper_id}", status_code=204)
def delete_paper(paper_id: str):
    """Delete a paper from R2 (if enabled) and the in-memory vector store."""
    # Remove from R2 if configured.
    if _R2_ENABLED:
        prefix = f"{_R2_PAPERS_PREFIX}/{paper_id}/"
        keys = list_objects(prefix)
        for key in keys:
            if not delete_object(key):
                logger.error("Failed to delete R2 object: %s", key)

    # Remove from in-memory vector store (all chunks with matching source_file).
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

    return None


RESERVED_PAPER_IDS = {"upload", "list", "new", "create"}


@router.get("/papers/{paper_id}")
def get_paper_metadata(paper_id: str):
    """Retrieve paper metadata from R2 (or return a stub if R2 is off)."""
    if paper_id in RESERVED_PAPER_IDS or not paper_id.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=_structured_error(
                400,
                "Invalid paper_id.",
                f"'{paper_id}' is a reserved path segment. "
                "Use POST /api/v1/papers/upload to upload a paper.",
            ),
        )
    if not _R2_ENABLED:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=_structured_error(
                404,
                "Paper not found.",
                "R2 storage is not configured. Metadata is not persisted.",
            ),
        )
    raw = download_fileobj(_metadata_r2_key(paper_id))
    if raw is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=_structured_error(
                404,
                "Paper not found.",
                f"No metadata found for paper_id={paper_id}",
            ),
        )
    return json.loads(raw)


@router.get("/papers")
def list_papers():
    """List all uploaded papers by scanning R2 metadata objects."""
    if not _R2_ENABLED:
        # When R2 is off, return an empty list — the frontend relies on
        # its own store for paper tracking.
        return {"papers": [], "count": 0}
    prefix = f"{_R2_PAPERS_PREFIX}/"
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
