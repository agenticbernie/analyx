import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.routing import APIRoute

from app.routers.agent import router as agent_router
from app.routers.analysis import router as analysis_router
from app.routers.health import router as health_router
from app.routers.models import router as models_router
from app.routers.papers import router as papers_router

logger = logging.getLogger(__name__)

app = FastAPI(
    title="Bernorix Agent API",
    version="0.1.0",
    description="AI-native statistical analysis engine. "
    "All math is executed natively via numpy/scipy — never by an LLM.",
)


@app.on_event("startup")
def _log_registered_routes():
    """Emit every registered route + method at startup for debugging."""
    for r in app.routes:
        if isinstance(r, APIRoute):
            logger.info(
                "route: %s %s -> %s",
                ",".join(sorted(r.methods - {"HEAD", "OPTIONS"})),
                r.path,
                r.endpoint.__name__,
            )


# CORS — allow only the known frontend origins.
#
# We use explicit origins instead of ``["*"]`` because ``allow_credentials=True``
# (required for file uploads and cookies) is **not** compatible with wildcard
# origins per the CORS spec — the browser would reject credentialed requests.
# Pinning origins also prevents any unexpected domain from making API calls
# in the event of a DNS rebind or proxy misconfiguration.
ALLOWED_ORIGINS = [
    "https://bernorix.onrender.com",
    "http://localhost:3000",
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*", "X-Upload-Timeout", "X-Requested-With"],
    expose_headers=["X-Processing-Timeout", "X-Actual-Timeout"],
)

app.include_router(agent_router, prefix="/api/v1/agent", tags=["agent"])
app.include_router(analysis_router)
app.include_router(health_router, prefix="/api/v1")
app.include_router(models_router)
app.include_router(papers_router)
