"""Tests for the paper upload endpoint."""

import asyncio

import httpx
import pytest

from app.main import app
from app.routers.papers import _run_processing


def request(method: str, path: str, **kwargs):
    async def _request():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            return await client.request(method, path, **kwargs)

    return asyncio.run(_request())


def _fake_pdf_bytes() -> bytes:
    """Return a minimal valid PDF (just enough for the parser to not crash)."""
    return (
        b"%PDF-1.4\n"
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n"
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n"
        b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792]"
        b" /Contents 4 0 R /Resources << /Font << >> >> >>\nendobj\n"
        b"4 0 obj\n<< /Length 44 >>\nstream\nBT /F1 12 Tf 100 700 Td"
        b" (Hello World) Tj ET\nendstream\nendobj\n"
        b"xref\n0 5\n0000000000 65535 f \n0000000009 00000 n \n"
        b"0000000058 00000 n \n0000000115 00000 n \n0000000266 00000 n \n"
        b"trailer\n<< /Size 5 /Root 1 0 R >>\nstartxref\n377\n"
        b"%%EOF\n"
    )


class TestUploadPaper:

    def test_upload_valid_pdf(self, monkeypatch):
        class Page:
            number = 1
            text_blocks = ["Hello world."]

        class Doc:
            title = "Test PDF"
            pages = [Page()]

        class Store:
            def add_chunks(self, chunks):
                return len(chunks)

        monkeypatch.setattr("app.routers.papers.parse_pdf", lambda _path: Doc())
        from app.services import vector_store

        monkeypatch.setattr(vector_store, "get_store", lambda: Store())

        r = request(
            "POST",
            "/api/v1/papers/upload",
            files={"file": ("test.pdf", _fake_pdf_bytes(), "application/pdf")},
        )
        assert r.status_code == 200
        body = r.json()
        assert "id" in body
        assert body["title"] is not None
        assert body["chunksIndexed"] > 0
        assert "warning" not in body

    def test_upload_rejects_non_pdf(self):
        r = request(
            "POST",
            "/api/v1/papers/upload",
            files={"file": ("test.txt", b"not a pdf", "text/plain")},
        )
        assert r.status_code == 400
        body = r.json()
        # structured error response
        assert body["detail"]["error"] is True
        assert "PDF" in body["detail"]["message"]

    def test_upload_rejects_empty_filename(self):
        """Empty filename produces a 422 validation error."""
        r = request(
            "POST",
            "/api/v1/papers/upload",
            files={"file": ("", b"", "application/pdf")},
        )
        assert r.status_code in (400, 422)

    def test_upload_rejects_large_file(self, monkeypatch):
        monkeypatch.setattr("app.routers.papers.MAX_FILE_SIZE", 10)
        large = b"x" * 11
        r = request(
            "POST",
            "/api/v1/papers/upload",
            files={"file": ("large.pdf", large, "application/pdf")},
        )
        assert r.status_code == 413

    def test_processing_rejects_textless_pdf(self, monkeypatch, tmp_path):
        class Page:
            number = 1
            text_blocks = []

        class Doc:
            title = "Scanned"
            pages = [Page()]

        monkeypatch.setattr("app.routers.papers.parse_pdf", lambda _path: Doc())
        pdf = tmp_path / "scan.pdf"
        pdf.write_bytes(b"%PDF-1.4\n%%EOF\n")

        with pytest.raises(Exception) as exc_info:
            _run_processing(str(pdf), "scan.pdf", "paper1", "", len(pdf.read_bytes()))

        assert getattr(exc_info.value, "status_code", None) == 422
        assert "No extractable text" in exc_info.value.detail["message"]
