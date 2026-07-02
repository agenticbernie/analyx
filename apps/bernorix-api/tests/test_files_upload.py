import asyncio
from io import BytesIO

import httpx
import pandas as pd
import pytest

from app.main import app
from app.services import dataset_storage


def request(method: str, path: str, **kwargs):
    async def _request():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            return await client.request(method, path, **kwargs)

    return asyncio.run(_request())


@pytest.fixture(autouse=True)
def _dataset_root(tmp_path, monkeypatch):
    monkeypatch.setattr(dataset_storage, "LOCAL_DATASET_ROOT", tmp_path / "datasets")


def _xlsx_bytes() -> bytes:
    buffer = BytesIO()
    pd.DataFrame({"x": [1, 2], "y": [3, 4]}).to_excel(buffer, index=False)
    return buffer.getvalue()


def test_upload_pdf_routes_to_paper_ingestion():
    response = request(
        "POST",
        "/api/v1/files/upload",
        files={"file": ("paper.pdf", b"%PDF-1.4\n%%EOF\n", "application/pdf")},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["file_type"] == "paper"
    assert body["paper_id"]
    assert body["job_id"]


def test_upload_csv_routes_to_dataset_storage():
    response = request(
        "POST",
        "/api/v1/files/upload",
        files={"file": ("sample.csv", b"x,y\n1,2\n", "text/csv")},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["file_type"] == "dataset"
    assert body["filename"] == "sample.csv"
    assert body["status"] == "ready"


def test_upload_xlsx_routes_to_dataset_storage():
    response = request(
        "POST",
        "/api/v1/files/upload",
        files={
            "file": (
                "sample.xlsx",
                _xlsx_bytes(),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["file_type"] == "dataset"
    assert body["filename"] == "sample.xlsx"


def test_upload_unsupported_file_rejected():
    response = request(
        "POST",
        "/api/v1/files/upload",
        files={"file": ("notes.txt", b"plain text", "text/plain")},
    )

    assert response.status_code == 400
    assert "Unsupported file type" in response.json()["detail"]
