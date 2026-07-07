import asyncio
from io import BytesIO

import httpx
import pandas as pd
import pytest

from app.core.sdk import core
from app.main import app
from app.services import dataset_storage


def request(method: str, path: str, **kwargs):
    async def _request():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            return await client.request(method, path, **kwargs)

    return asyncio.run(_request())


def _xlsx_bytes() -> bytes:
    buffer = BytesIO()
    pd.DataFrame({"x": [1, 2], "y": [3, 4]}).to_excel(buffer, index=False)
    return buffer.getvalue()


@pytest.fixture(autouse=True)
def _dataset_root(tmp_path, monkeypatch):
    monkeypatch.setattr(dataset_storage, "LOCAL_DATASET_ROOT", tmp_path / "datasets")


def test_upload_csv_accepted():
    response = request(
        "POST",
        "/api/v1/datasets/upload",
        files={"file": ("sample.csv", b"x,y\n1,2\n", "text/csv")},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["filename"] == "sample.csv"
    assert body["storage_backend"] == "local"
    assert body["data_file_path"].endswith("sample.csv")


def test_upload_xlsx_accepted():
    response = request(
        "POST",
        "/api/v1/datasets/upload",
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
    assert body["filename"] == "sample.xlsx"
    assert body["content_type"] == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def test_upload_pdf_rejected_by_dataset_endpoint():
    response = request(
        "POST",
        "/api/v1/datasets/upload",
        files={"file": ("paper.pdf", b"%PDF-1.4\n%%EOF\n", "application/pdf")},
    )

    assert response.status_code == 400
    assert "CSV, XLS, and XLSX" in response.json()["detail"]


def test_upload_unsupported_file_rejected():
    response = request(
        "POST",
        "/api/v1/datasets/upload",
        files={"file": ("notes.txt", b"plain text", "text/plain")},
    )

    assert response.status_code == 400
    assert "CSV, XLS, and XLSX" in response.json()["detail"]


def test_dataset_metadata_endpoint_returns_metadata():
    upload = request(
        "POST",
        "/api/v1/datasets/upload",
        files={"file": ("sample.csv", b"x,y\n1,2\n", "text/csv")},
    )
    dataset_id = upload.json()["dataset_id"]

    response = request("GET", f"/api/v1/datasets/{dataset_id}")

    assert response.status_code == 200
    assert response.json()["dataset_id"] == dataset_id


def test_xlsx_can_be_read_by_core(tmp_path):
    path = tmp_path / "sample.xlsx"
    pd.DataFrame({"x": [1, 2], "y": [3, 4]}).to_excel(path, index=False)

    frame = core._load_data(str(path))

    assert list(frame.columns) == ["x", "y"]
    assert frame.shape == (2, 2)


def test_dataset_preview_returns_columns_and_rows():
    upload = request(
        "POST",
        "/api/v1/datasets/upload",
        files={"file": ("sample.csv", b"name,age,score\nAlice,30,85.5\nBob,25,92.0\n", "text/csv")},
    )
    dataset_id = upload.json()["dataset_id"]

    response = request("GET", f"/api/v1/datasets/{dataset_id}/preview")

    assert response.status_code == 200
    body = response.json()
    assert body["dataset_id"] == dataset_id
    assert body["column_count"] == 3
    assert len(body["columns"]) == 3
    assert body["columns"][0]["name"] == "name"
    assert body["columns"][2]["inferred_type"] in ("float", "text")
    assert len(body["preview_rows"]) == 2
    assert body["preview_rows"][0]["name"] == "Alice"


def test_dataset_preview_404():
    response = request("GET", "/api/v1/datasets/nonexistent/preview")
    assert response.status_code == 404


def test_upload_file_content_validation_rejects_empty_file():
    response = request(
        "POST",
        "/api/v1/files/upload",
        files={"file": ("data.csv", b"", "text/csv")},
    )
    assert response.status_code == 400
    assert "empty" in response.json()["detail"].lower()
