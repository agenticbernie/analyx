"""Tests for the lightweight health-check endpoints."""

import asyncio

import httpx

from app.main import app


def request(method: str, path: str, **kwargs):
    async def _request():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            return await client.request(method, path, **kwargs)

    return asyncio.run(_request())


class TestHealthEndpoint:

    def test_health_returns_200(self):
        """GET /api/v1/health must return 200 OK."""
        response = request("GET", "/api/v1/health")
        assert response.status_code == 200

    def test_health_response_shape(self):
        """Response must contain status, service, and timestamp."""
        response = request("GET", "/api/v1/health")
        body = response.json()
        assert body["status"] == "healthy"
        assert body["service"] == "bernorix-api"
        assert "timestamp" in body

    def test_health_timestamp_is_iso_format(self):
        """Timestamp must be a valid ISO-8601 datetime string."""
        response = request("GET", "/api/v1/health")
        from datetime import datetime
        ts = response.json()["timestamp"]
        parsed = datetime.fromisoformat(ts)
        assert parsed is not None

    def test_health_is_lightweight(self):
        """No unexpected keys in response (should stay minimal)."""
        response = request("GET", "/api/v1/health")
        keys = set(response.json().keys())
        assert keys == {"status", "service", "timestamp"}


class TestReadinessEndpoint:

    def test_readiness_returns_200(self):
        """GET /api/v1/health/ready should return 200 when SDK loads."""
        response = request("GET", "/api/v1/health/ready")
        assert response.status_code == 200

    def test_readiness_response_shape(self):
        """Response must contain status == 'ready'."""
        response = request("GET", "/api/v1/health/ready")
        body = response.json()
        assert body["status"] == "ready"

    def test_health_and_readiness_independent(self):
        """Both endpoints must work independently."""
        h = request("GET", "/api/v1/health")
        r = request("GET", "/api/v1/health/ready")
        assert h.status_code == 200
        assert r.status_code == 200
        assert h.json()["status"] == "healthy"
        assert r.json()["status"] == "ready"
