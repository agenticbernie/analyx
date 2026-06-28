"""PDF upload and ingestion endpoints."""

import os
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, File, HTTPException, UploadFile, status

from app.services.chunker import chunk_by_sections, Chunk
from app.services.pdf_parser import parse_pdf
from app.services.vector_store import get_store

router = APIRouter(prefix="/api/v1", tags=["papers"])

UPLOAD_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "uploads")
MAX_FILE_SIZE = 10 * 1024 * 1024  # 10 MB

os.makedirs(UPLOAD_DIR, exist_ok=True)


@router.post("/papers/upload")
async def upload_paper(file: UploadFile = File(...)) -> dict:
    """Upload a PDF, parse it, chunk it, and index it into the vector store."""
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only PDF files are accepted.",
        )

    content = await file.read()
    if len(content) > MAX_FILE_SIZE:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail="File exceeds the 10 MB limit.",
        )

    paper_id = uuid.uuid4().hex[:12]
    safe_name = f"{paper_id}_{file.filename}"
    save_path = os.path.join(UPLOAD_DIR, safe_name)
    with open(save_path, "wb") as f:
        f.write(content)

    try:
        doc = parse_pdf(save_path)
    except Exception as exc:
        if os.path.exists(save_path):
            os.remove(save_path)
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Failed to parse PDF: {exc}",
        )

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

    return {
        "id": paper_id,
        "title": doc.title or file.filename,
        "filename": file.filename,
        "page_count": len(doc.pages),
        "chunksIndexed": len(all_chunks),
        "uploadedAt": datetime.now(timezone.utc).isoformat(),
    }
