"""Tests for the lightweight health-check endpoints."""

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


class TestHealthEndpoint:

    def test_health_returns_200(self):
        """GET /api/v1/health must return 200 OK."""
        response = client.get("/api/v1/health")
        assert response.status_code == 200

    def test_health_response_shape(self):
        """Response must contain status, service, and timestamp."""
        response = client.get("/api/v1/health")
        body = response.json()
        assert body["status"] == "healthy"
        assert body["service"] == "bernorix-api"
        assert "timestamp" in body

    def test_health_timestamp_is_iso_format(self):
        """Timestamp must be a valid ISO-8601 datetime string."""
        response = client.get("/api/v1/health")
        from datetime import datetime
        ts = response.json()["timestamp"]
        parsed = datetime.fromisoformat(ts)
        assert parsed is not None

    def test_health_is_lightweight(self):
        """No unexpected keys in response (should stay minimal)."""
        response = client.get("/api/v1/health")
        keys = set(response.json().keys())
        assert keys == {"status", "service", "timestamp"}


class TestReadinessEndpoint:

    def test_readiness_returns_200(self):
        """GET /api/v1/health/ready should return 200 when SDK loads."""
        response = client.get("/api/v1/health/ready")
        assert response.status_code == 200

    def test_readiness_response_shape(self):
        """Response must contain status == 'ready'."""
        response = client.get("/api/v1/health/ready")
        body = response.json()
        assert body["status"] == "ready"

    def test_health_and_readiness_independent(self):
        """Both endpoints must work independently."""
        h = client.get("/api/v1/health")
        r = client.get("/api/v1/health/ready")
        assert h.status_code == 200
        assert r.status_code == 200
        assert h.json()["status"] == "healthy"
        assert r.json()["status"] == "ready"
