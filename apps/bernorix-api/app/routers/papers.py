"""PDF upload and ingestion endpoints."""

import logging
import os
import sys
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, File, HTTPException, Request, UploadFile, status

from app.services.chunker import Chunk, chunk_by_sections
from app.services.pdf_parser import parse_pdf
from app.services.vector_store import get_store

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1", tags=["papers"])

# Use /tmp/uploads so it's writable in Docker (Render, local, etc.)
# without needing to chown any app-owned directory.
UPLOAD_DIR = "/tmp/uploads"
MAX_FILE_SIZE = 10 * 1024 * 1024  # 10 MB
MAX_PARSE_SECONDS = 30

os.makedirs(UPLOAD_DIR, exist_ok=True)


def _structured_error(
    status_code: int,
    message: str,
    detail: str | None = None,
) -> dict:
    """Return a structured JSON error dict that the frontend can parse."""
    return {
        "error": True,
        "status_code": status_code,
        "message": message,
        "detail": detail,
    }


@router.post("/papers/upload")
async def upload_paper(request: Request, file: UploadFile = File(...)) -> dict:
    """Upload a PDF, parse it, chunk it, and index it into the vector store."""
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

    # ── Stream save (avoid OOM on 512 MB Render containers) ──────
    paper_id = uuid.uuid4().hex[:12]
    safe_name = f"{paper_id}_{file.filename}"
    save_path = os.path.join(UPLOAD_DIR, safe_name)

    total_read = 0
    try:
        with open(save_path, "wb") as f:
            while True:
                chunk = await file.read(64 * 1024)  # 64 KB chunks
                if not chunk:
                    break
                total_read += len(chunk)
                if total_read > MAX_FILE_SIZE:
                    f.close()
                    os.remove(save_path)
                    raise HTTPException(
                        status_code=413,
                        detail=_structured_error(
                            413,
                            f"File exceeds the {MAX_FILE_SIZE // (1024 * 1024)} MB limit.",
                            f"Read {total_read} bytes so far.",
                        ),
                    )
                f.write(chunk)
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Failed to save uploaded file")
        if os.path.exists(save_path):
            os.remove(save_path)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=_structured_error(
                500,
                "Failed to save uploaded file.",
                str(exc),
            ),
        )

    # ── Parse PDF ────────────────────────────────────────────────
    try:
        doc = parse_pdf(save_path)
    except Exception as exc:
        logger.exception("Failed to parse PDF: %s", save_path)
        if os.path.exists(save_path):
            os.remove(save_path)
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=_structured_error(
                422,
                "Failed to parse PDF. The file may be corrupted or scanned.",
                str(exc),
            ),
        )

    # ── Chunk & index ───────────────────────────────────────────
    try:
        all_chunks: list[Chunk] = []
        for page in doc.pages:
            text = "\n".join(page.text_blocks)
            all_chunks.extend(
                chunk_by_sections(
                    text,
                    source_file=save_path,
                    page_number=page.number,
                )
            )

        vector_store = get_store()
        vector_store.add_chunks(all_chunks)
    except Exception as exc:
        logger.exception("Failed to chunk or index PDF: %s", paper_id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=_structured_error(
                500,
                "Failed to chunk or index the PDF.",
                str(exc),
            ),
        )

    return {
        "id": paper_id,
        "title": doc.title or file.filename,
        "filename": file.filename,
        "page_count": len(doc.pages),
        "chunksIndexed": len(all_chunks),
        "uploadedAt": datetime.now(timezone.utc).isoformat(),
    }
