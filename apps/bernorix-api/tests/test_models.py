"""Tests for the model listing and recommendation endpoints."""

import asyncio

import httpx

from app.main import app


def request(method: str, path: str, **kwargs):
    async def _request():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            return await client.request(method, path, **kwargs)

    return asyncio.run(_request())


class TestListModels:

    def test_list_returns_200(self):
        r = request("GET", "/api/v1/models")
        assert r.status_code == 200

    def test_list_returns_array(self):
        r = request("GET", "/api/v1/models")
        data = r.json()
        assert isinstance(data, list)
        assert len(data) == 4

    def test_each_model_has_required_fields(self):
        r = request("GET", "/api/v1/models")
        for m in r.json():
            assert "id" in m
            assert "name" in m
            assert "tier" in m
            assert m["tier"] in ("power", "safety_net")
            assert "status" in m
            assert m["status"] in ("online_verified", "rate_limit_prone", "offline")
            assert "tag" in m

    def test_tier1_power_models_have_context_length(self):
        r = request("GET", "/api/v1/models")
        for m in r.json():
            if m["tier"] == "power":
                assert m["context_length"] is not None, f"{m['name']} missing context_length"

    def test_tier2_safety_net_may_have_null_context(self):
        r = request("GET", "/api/v1/models")
        safety = [m for m in r.json() if m["tier"] == "safety_net"]
        for m in safety:
            assert m["context_length"] is None


class TestRecommendModel:

    def test_recommend_returns_200(self):
        r = request("GET", "/api/v1/models/recommend?task_type=chat")
        assert r.status_code == 200

    def test_recommend_returns_model_object(self):
        r = request("GET", "/api/v1/models/recommend?task_type=chat")
        body = r.json()
        assert "id" in body
        assert "name" in body

    def test_recommend_chat_returns_llama(self):
        """The chat task is mapped to Llama 3.3 70B in TASK_PRIMARY_MAP."""
        r = request("GET", "/api/v1/models/recommend?task_type=chat")
        assert "llama" in r.json()["id"].lower()

    def test_recommend_unknown_task_uses_default(self):
        r = request("GET", "/api/v1/models/recommend?task_type=unknown_task_xyz")
        assert r.status_code == 200
        assert r.json()["id"] == "nvidia/nemotron-3-ultra-550b-a55b:free"

    def test_recommend_missing_param_uses_default(self):
        r = request("GET", "/api/v1/models/recommend")
        assert r.status_code == 200
        assert r.json()["id"] == "meta-llama/llama-3.3-70b-instruct:free"


class TestModelOptionsEndpoint:

    def test_options_returns_openai_and_kimi(self):
        r = request("GET", "/api/v1/models/options")
        assert r.status_code == 200
        values = [item["value"] for item in r.json()]
        assert values == ["openai-recommended", "kimi-k2.6"]

    def test_default_is_openai(self):
        r = request("GET", "/api/v1/models/options")
        default_options = [item for item in r.json() if item["is_default"]]
        assert len(default_options) == 1
        assert default_options[0]["value"] == "openai-recommended"
