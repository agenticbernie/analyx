"""Tests for the paper upload endpoint."""

from io import BytesIO

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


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

    def test_upload_valid_pdf(self):
        r = client.post(
            "/api/v1/papers/upload",
            files={"file": ("test.pdf", _fake_pdf_bytes(), "application/pdf")},
        )
        assert r.status_code == 200
        body = r.json()
        assert "id" in body
        assert body["title"] is not None
        assert body["chunksIndexed"] >= 0

    def test_upload_rejects_non_pdf(self):
        r = client.post(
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
        r = client.post(
            "/api/v1/papers/upload",
            files={"file": ("", b"", "application/pdf")},
        )
        assert r.status_code == 422

    def test_upload_rejects_large_file(self):
        large = b"x" * (10 * 1024 * 1024 + 1)
        r = client.post(
            "/api/v1/papers/upload",
            files={"file": ("large.pdf", large, "application/pdf")},
        )
        assert r.status_code == 413
