"""Regression tests for API issues that directly affect frontend UX."""

import asyncio
import json
import sys
import types

import httpx

from app.agent.tools import EXTRACT_PATH_DIAGRAM
from app.main import app


def request(method: str, path: str, **kwargs):
    async def _request():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            return await client.request(method, path, **kwargs)

    return asyncio.run(_request())


def test_unsupported_analysis_method_is_rejected():
    response = request(
        "POST",
        "/api/v1/analyze",
        json={
            "method": "efa",
            "model_syntax": "F =~ x + y",
            "data_file_path": "/tmp/missing.csv",
        },
    )

    assert response.status_code == 422


def test_preprocess_missing_file_returns_400():
    response = request(
        "POST",
        "/api/v1/preprocess",
        json={"data_file_path": "/tmp/does-not-exist.csv"},
    )

    assert response.status_code == 400
    assert "Data file not found" in response.json()["detail"]


def test_extract_diagram_passes_tool_definition_as_tools(monkeypatch):
    def fake_call_llm(messages, model=None, tools=None, routing=None):
        assert model is None
        assert tools == [EXTRACT_PATH_DIAGRAM]
        return (
            {
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {
                                    "nodes": [
                                        {
                                            "id": "x",
                                            "label": "X",
                                            "type": "INDEPENDENT",
                                        }
                                    ],
                                    "edges": [],
                                }
                            )
                        }
                    }
                ]
            },
            None,
        )

    fake_orchestrator = types.ModuleType("app.agent.orchestrator")
    fake_orchestrator.call_llm = fake_call_llm

    def extract_diagram_from_response(response):
        return json.loads(response["choices"][0]["message"]["content"]), None

    fake_orchestrator.extract_diagram_from_response = extract_diagram_from_response

    monkeypatch.setitem(sys.modules, "app.agent.orchestrator", fake_orchestrator)
    monkeypatch.setattr(
        "app.routers.agent._retrieve_paper_context",
        lambda _paper_ids: ("research context", 1),
    )

    response = request(
        "POST",
        "/api/v1/agent/extract-diagram",
        json={"paper_ids": ["paper1"]},
    )

    assert response.status_code == 200
    assert response.json()["nodes"][0]["id"] == "x"


def test_extract_diagram_hides_raw_rate_limit_error(monkeypatch):
    def fake_call_llm(messages, model=None, tools=None, routing=None):
        return {"choices": [{"message": {"content": "{}"}}]}, None

    fake_orchestrator = types.ModuleType("app.agent.orchestrator")
    fake_orchestrator.call_llm = fake_call_llm

    def extract_diagram_from_response(response):
        return None, (
            "LLM provider failed: LLM call failed after 3 attempts. "
            "Last error on qwen/qwen3-coder:free: RateLimitError 429"
        )

    fake_orchestrator.extract_diagram_from_response = extract_diagram_from_response

    monkeypatch.setitem(sys.modules, "app.agent.orchestrator", fake_orchestrator)
    monkeypatch.setattr("app.routers.agent._retrieve_paper_context", lambda _paper_ids: ("research context", 1))

    response = request(
        "POST",
        "/api/v1/agent/extract-diagram",
        json={"paper_ids": ["paper1"]},
    )

    assert response.status_code == 200
    warning = response.json()["warning"]
    assert warning == (
        "LLM servers are currently busy. "
        "Please try again in 1 minute or add variables manually."
    )
    assert "qwen/qwen3-coder" not in warning
    assert "RateLimitError" not in warning
