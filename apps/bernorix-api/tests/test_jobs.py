import asyncio
import os
import time

import httpx
import pytest

from app.jobs import tasks as job_tasks
from app.jobs import reset_job_store, set_job_store
from app.jobs.runner import run_worker_once
from app.jobs.store import InMemoryJobStore
from app.main import app


def request(method: str, path: str, **kwargs):
    async def _request():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            return await client.request(method, path, **kwargs)

    return asyncio.run(_request())


@pytest.fixture()
def job_store():
    store = InMemoryJobStore()
    set_job_store(store)
    yield store
    reset_job_store()


def test_job_creation_returns_job_id_quickly(job_store):
    started = time.monotonic()
    response = request(
        "POST",
        "/api/v1/jobs/analyze",
        json={
            "method": "descriptive",
            "model_syntax": "Y ~ X",
            "data_file_path": "/tmp/data.csv",
            "options": {},
        },
    )

    assert response.status_code == 200
    assert response.json()["job_id"]
    assert time.monotonic() - started < 1


def test_job_creation_does_not_call_llm(job_store, monkeypatch):
    called = {"value": False}

    def fake_call_llm(*args, **kwargs):
        called["value"] = True
        raise AssertionError("LLM should not be called on job creation")

    monkeypatch.setattr("app.agent.orchestrator.call_llm", fake_call_llm)

    response = request(
        "POST",
        "/api/v1/jobs/extract-diagram",
        json={"paper_ids": ["paper1"]},
    )

    assert response.status_code == 200
    assert response.json()["status"] == "queued"
    assert called["value"] is False


def test_job_status_endpoint_returns_queued_running_completed(job_store):
    job = job_store.create_job("analyze", {"method": "descriptive"})
    queued = request("GET", f"/api/v1/jobs/{job.job_id}")
    assert queued.status_code == 200
    assert queued.json()["status"] == "queued"

    job_store.update_job_status(job.job_id, "running", progress_percent=35)
    running = request("GET", f"/api/v1/jobs/{job.job_id}")
    assert running.status_code == 200
    assert running.json()["status"] == "running"
    assert running.json()["progress_percent"] == 35

    job_store.update_job_status(
        job.job_id,
        "completed",
        progress_percent=100,
        result_summary={"status": "success"},
    )
    completed = request("GET", f"/api/v1/jobs/{job.job_id}")
    assert completed.status_code == 200
    assert completed.json()["status"] == "completed"


def test_events_endpoint_returns_ordered_events(job_store):
    job = job_store.create_job("analyze", {"method": "descriptive"})
    job_store.append_event(job.job_id, "queued", "Queued", 0)
    job_store.append_event(job.job_id, "running", "Running", 50)
    job_store.append_event(job.job_id, "completed", "Done", 100)

    response = request("GET", f"/api/v1/jobs/{job.job_id}/events")

    assert response.status_code == 200
    stages = [event["stage"] for event in response.json()]
    assert stages == ["queued", "running", "completed"]


def test_result_endpoint_does_not_500_before_completion(job_store):
    job = job_store.create_job("analyze", {"method": "descriptive"})

    response = request("GET", f"/api/v1/jobs/{job.job_id}/result")

    assert response.status_code == 200
    assert response.json()["status"] == "queued"
    assert response.json()["result"] is None


def test_worker_can_run_mocked_analyze_job(job_store, monkeypatch):
    from app.core.schema import AnalysisResult

    monkeypatch.setattr(
        "app.jobs.tasks.core.run_analysis",
        lambda _request: AnalysisResult(
            status="success",
            coefficients={"x->y": 0.42},
            p_values={"x->y": 0.01},
            fit_indices={"cfi": 0.95},
            error_message=None,
            execution_time_ms=12.5,
        ),
    )

    job = job_store.create_job(
        "analyze",
        {
            "method": "descriptive",
            "model_syntax": "Y ~ X",
            "data_file_path": "/tmp/data.csv",
            "options": {},
        },
    )

    assert run_worker_once(job_store) is True
    stored = job_store.get_job(job.job_id)
    assert stored is not None
    assert stored.status == "completed"
    assert stored.result_summary["status"] == "success"


def test_failed_llm_call_becomes_failed_recoverable(job_store, monkeypatch):
    monkeypatch.setattr(
        "app.jobs.tasks.retrieve_paper_context",
        lambda _paper_ids, max_chars=None: ("research context", 1, False),
    )
    monkeypatch.setattr("app.jobs.tasks.call_llm", lambda *args, **kwargs: ({}, None))
    monkeypatch.setattr(
        "app.jobs.tasks.extract_diagram_from_response",
        lambda _response: (
            None,
            "LLM provider failed: LLM call failed after 2 attempts. Rate limit 429",
        ),
    )

    job = job_store.create_job("extract_diagram", {"paper_ids": ["paper1"]})

    assert run_worker_once(job_store) is True
    stored = job_store.get_job(job.job_id)
    assert stored is not None
    assert stored.status == "failed_recoverable"
    assert "429" in (stored.error_message or "")


def test_run_extract_diagram_job_uses_groq_when_configured(job_store, monkeypatch):
    calls = []

    monkeypatch.setattr(
        "app.jobs.tasks.retrieve_paper_context",
        lambda _paper_ids, max_chars=None: ("research context", 1, False),
    )
    monkeypatch.setattr(job_tasks, "LLM_PRIMARY_PROVIDER", "groq")
    monkeypatch.setattr(job_tasks, "GROQ_EXTRACT_MODEL", "openai/gpt-oss-120b")
    monkeypatch.setattr(
        job_tasks,
        "OPENROUTER_EXTRACT_FALLBACK_MODEL",
        "nvidia/nemotron-3-ultra-550b-a55b:free",
    )
    monkeypatch.setenv("GROQ_API_KEY", "test-groq-key")

    def fake_call_llm(*args, **kwargs):
        calls.append(kwargs)
        return (
            {
                "choices": [
                    {
                        "message": {
                            "content": '{"nodes":[{"id":"x","label":"X","type":"INDEPENDENT"}],"edges":[]}',
                            "role": "assistant",
                        }
                    }
                ]
            },
            type(
                "Log",
                (),
                {
                    "provider_used": kwargs["provider"],
                    "model_used": kwargs["model"],
                    "latency_ms": 12.0,
                    "fallback_triggered": False,
                    "error_type": None,
                },
            )(),
        )

    monkeypatch.setattr("app.jobs.tasks.call_llm", fake_call_llm)

    job = job_store.create_job("extract_diagram", {"paper_ids": ["paper1"]})

    assert run_worker_once(job_store) is True
    assert calls
    assert calls[0]["provider"] == "groq"
    assert calls[0]["model"] == "openai/gpt-oss-120b"
    assert calls[0]["fallback_provider"] == "openrouter"
    assert calls[0]["fallback_model"] == "nvidia/nemotron-3-ultra-550b-a55b:free"
    assert calls[0]["max_attempts"] == 1


def test_groq_failure_falls_back_to_openrouter_once(job_store, monkeypatch):
    calls = []

    monkeypatch.setattr(
        "app.jobs.tasks.retrieve_paper_context",
        lambda _paper_ids, max_chars=None: ("research context", 1, False),
    )
    monkeypatch.setattr(job_tasks, "LLM_PRIMARY_PROVIDER", "groq")
    monkeypatch.setattr(job_tasks, "GROQ_EXTRACT_MODEL", "openai/gpt-oss-120b")
    monkeypatch.setattr(
        job_tasks,
        "OPENROUTER_EXTRACT_FALLBACK_MODEL",
        "nvidia/nemotron-3-ultra-550b-a55b:free",
    )
    monkeypatch.setenv("GROQ_API_KEY", "test-groq-key")

    def fake_call_llm(*args, **kwargs):
        calls.append(kwargs)
        if len(calls) == 1:
            return (
                {
                    "choices": [
                        {
                            "message": {
                                "content": "not valid diagram json",
                                "role": "assistant",
                            }
                        }
                    ]
                },
                type(
                    "Log",
                    (),
                    {
                        "provider_used": "groq",
                        "model_used": "openai/gpt-oss-120b",
                        "latency_ms": 14.0,
                        "fallback_triggered": False,
                        "error_type": None,
                    },
                )(),
            )
        return (
            {
                "choices": [
                    {
                        "message": {
                            "content": '{"nodes":[{"id":"x","label":"X","type":"INDEPENDENT"}],"edges":[]}',
                            "role": "assistant",
                        }
                    }
                ]
            },
            type(
                "Log",
                (),
                {
                    "provider_used": "openrouter",
                    "model_used": "nvidia/nemotron-3-ultra-550b-a55b:free",
                    "latency_ms": 21.0,
                    "fallback_triggered": False,
                    "error_type": None,
                },
            )(),
        )

    monkeypatch.setattr("app.jobs.tasks.call_llm", fake_call_llm)

    job = job_store.create_job("extract_diagram", {"paper_ids": ["paper1"]})

    assert run_worker_once(job_store) is True
    assert len(calls) == 2
    assert calls[0]["provider"] == "groq"
    assert calls[1]["provider"] == "openrouter"
    assert calls[1]["max_attempts"] == 1
    stored = job_store.get_job(job.job_id)
    assert stored is not None
    assert stored.status == "completed"


def test_extract_diagram_max_attempts_defaults_to_one():
    assert job_tasks.EXTRACT_DIAGRAM_MAX_ATTEMPTS == 1


def test_analysis_job_resolves_local_dataset_path(job_store, monkeypatch, tmp_path):
    dataset_path = tmp_path / "sample.csv"
    dataset_path.write_text("x,y\n1,2\n", encoding="utf-8")
    captured = {}

    from app.core.schema import AnalysisResult

    def fake_run_analysis(request):
        captured["path"] = request.data_file_path
        captured["exists"] = dataset_path.exists()
        return AnalysisResult(
            status="success",
            coefficients={"x->y": 0.5},
            p_values={"x->y": 0.01},
            fit_indices={},
            error_message=None,
            execution_time_ms=5,
        )

    monkeypatch.setattr("app.jobs.tasks.core.run_analysis", fake_run_analysis)

    job = job_store.create_job(
        "analyze",
        {
            "method": "descriptive",
            "model_syntax": "Y ~ X",
            "data_file_path": str(dataset_path),
            "options": {
                "dataset_id": "dataset1",
                "storage_backend": "local",
            },
        },
    )

    assert run_worker_once(job_store) is True
    assert captured["path"] == str(dataset_path)
    assert captured["exists"] is True


def test_analysis_job_resolves_r2_dataset_path(job_store, monkeypatch, tmp_path):
    captured = {}

    from app.core.schema import AnalysisResult

    monkeypatch.setattr(
        "app.jobs.tasks.resolve_dataset_to_local_path",
        lambda storage_backend, data_file_path: (str(tmp_path / "downloaded.xlsx"), True),
    )
    (tmp_path / "downloaded.xlsx").write_bytes(b"fake excel bytes")

    def fake_run_analysis(request):
        captured["path"] = request.data_file_path
        captured["exists_during_run"] = os.path.exists(request.data_file_path)
        return AnalysisResult(
            status="success",
            coefficients={"x->y": 0.5},
            p_values={"x->y": 0.01},
            fit_indices={},
            error_message=None,
            execution_time_ms=5,
        )

    monkeypatch.setattr("app.jobs.tasks.core.run_analysis", fake_run_analysis)

    job = job_store.create_job(
        "analyze",
        {
            "method": "descriptive",
            "model_syntax": "Y ~ X",
            "data_file_path": "datasets/dataset1/sample.xlsx",
            "options": {
                "dataset_id": "dataset1",
                "storage_backend": "r2",
            },
        },
    )

    resolved_path = str(tmp_path / "downloaded.xlsx")
    assert run_worker_once(job_store) is True
    assert captured["path"] == resolved_path
    assert captured["exists_during_run"] is True
    assert os.path.exists(resolved_path) is False


def test_existing_sync_endpoints_still_import_and_route_correctly(job_store):
    analyze = request(
        "POST",
        "/api/v1/analyze",
        json={
            "method": "efa",
            "model_syntax": "F =~ x + y",
            "data_file_path": "/tmp/missing.csv",
        },
    )
    assert analyze.status_code == 422

    analyze_retry = request(
        "POST",
        "/api/v1/analyze/with-retry",
        json={
            "method": "pls_sem",
            "model_syntax": "Y ~ X",
            "data_file_path": "/tmp/missing.csv",
            "max_retries": 1,
        },
    )
    assert analyze_retry.status_code == 200

    extract = request("POST", "/api/v1/agent/extract-diagram", json={"paper_ids": []})
    assert extract.status_code == 200

    jobs = request(
        "POST",
        "/api/v1/jobs/analyze",
        json={
            "method": "descriptive",
            "model_syntax": "Y ~ X",
            "data_file_path": "/tmp/missing.csv",
            "options": {},
        },
    )
    assert jobs.status_code == 200
