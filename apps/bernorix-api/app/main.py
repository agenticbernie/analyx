import logging
import os
import threading

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.routing import APIRoute

from app.jobs import configure_job_store
from app.jobs.runner import JOB_WORKER_CONCURRENCY, run_worker_forever
from app.routers.agent import router as agent_router
from app.routers.analysis import router as analysis_router
from app.routers.health import router as health_router
from app.routers.jobs import router as jobs_router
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


@app.on_event("startup")
def _init_job_backend():
    store = configure_job_store()
    app.state.job_store = store

    run_in_process_worker = os.getenv("RUN_IN_PROCESS_WORKER", "true").lower() == "true"
    if os.getenv("PYTEST_CURRENT_TEST"):
        run_in_process_worker = False

    logger.info(
        "job backend=%s worker_concurrency=%s run_in_process_worker=%s",
        type(store).__name__,
        JOB_WORKER_CONCURRENCY,
        run_in_process_worker,
    )

    if run_in_process_worker:
        stop_event = threading.Event()
        worker_thread = threading.Thread(
            target=run_worker_forever,
            kwargs={"store": store, "stop_event": stop_event},
            daemon=True,
            name="bernorix-job-worker",
        )
        worker_thread.start()
        app.state.job_worker_stop_event = stop_event
        app.state.job_worker_thread = worker_thread


@app.on_event("shutdown")
def _shutdown_job_worker():
    stop_event = getattr(app.state, "job_worker_stop_event", None)
    worker_thread = getattr(app.state, "job_worker_thread", None)
    if stop_event is not None:
        stop_event.set()
    if worker_thread is not None and worker_thread.is_alive():
        worker_thread.join(timeout=5)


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
app.include_router(jobs_router)
app.include_router(models_router)
app.include_router(papers_router)
