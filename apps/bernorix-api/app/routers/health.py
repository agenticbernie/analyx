"""Lightweight health-check endpoints for external monitoring (UptimeRobot).

.. warning::

    ``/health`` MUST remain extremely lightweight — no database calls,
    no file I/O, no heavy imports.  Render free-tier instances are
    billed by CPU-second; a heavy health check wastes allocated
    monthly hours and can trigger false-down alerts during cold starts.
"""

from datetime import datetime, timezone

from fastapi import APIRouter, Response, status

router = APIRouter(tags=["health"])


@router.get("/health")
async def health():
    """Lightweight liveness probe for UptimeRobot / Render.

    Returns HTTP 200 immediately with zero dependencies.  No database
    pool check, no file access, no heavy imports — just a static JSON
    payload.  Keeps Render free-tier CPU consumption at a minimum.
    """
    return {
        "status": "healthy",
        "service": "bernorix-api",
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


@router.get("/health/ready")
async def readiness(response: Response):
    """Readiness probe — verifies the AnalyxCore SDK imports cleanly.

    Returns HTTP 200 if the core SDK can be imported without error,
    HTTP 503 if the import fails (e.g. missing dependency).
    """
    try:
        from app.core.sdk import core  # noqa: F401

        return {"status": "ready"}
    except ImportError as exc:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {
            "status": "unavailable",
            "detail": f"AnalyxCore import failed: {exc}",
        }
