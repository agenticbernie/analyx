import logging
import os
import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.routing import APIRoute

from app.jobs import configure_job_store
from app.jobs.runner import JOB_WORKER_CONCURRENCY, run_worker_forever
from app.routers.analysis import router as analysis_router
from app.routers.datasets import router as datasets_router
from app.routers.health import router as health_router
from app.routers.files import router as files_router
from app.routers.jobs import router as jobs_router
from app.routers.models import router as models_router

logger = logging.getLogger(__name__)

DEFAULT_ALLOWED_ORIGINS = [
    "https://bernorix.onrender.com",
    "http://localhost:3000",
]


def _load_allowed_origins() -> list[str]:
    raw_origins = os.getenv("ALLOWED_ORIGINS", "")
    if not raw_origins.strip():
        return DEFAULT_ALLOWED_ORIGINS

    parsed_origins = [
        origin.strip()
        for origin in raw_origins.split(",")
        if origin.strip()
    ]
    return parsed_origins or DEFAULT_ALLOWED_ORIGINS


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    for r in app.routes:
        if isinstance(r, APIRoute):
            logger.info(
                "route: %s %s -> %s",
                ",".join(sorted(r.methods - {"HEAD", "OPTIONS"})),
                r.path,
                r.endpoint.__name__,
            )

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

    stop_event = threading.Event()
    if run_in_process_worker:
        worker_thread = threading.Thread(
            target=run_worker_forever,
            kwargs={"store": store, "stop_event": stop_event},
            daemon=True,
            name="bernorix-job-worker",
        )
        worker_thread.start()
        app.state.job_worker_stop_event = stop_event
        app.state.job_worker_thread = worker_thread

    yield

    # Shutdown
    if stop_event is not None:
        stop_event.set()
    worker_thread = getattr(app.state, "job_worker_thread", None)
    if worker_thread is not None and worker_thread.is_alive():
        worker_thread.join(timeout=5)


app = FastAPI(
    title="Bernorix — Data Analysis Platform",
    version="0.2.0",
    description="Upload datasets (CSV/XLS/XLSX), preview data, run statistical analysis, and export results. "
    "All math is executed natively via numpy/scipy — never by an LLM.",
    lifespan=lifespan,
)


# CORS — allow only the known frontend origins.
#
# We use explicit origins instead of ``["*"]`` because ``allow_credentials=True``
# (required for file uploads and cookies) is **not** compatible with wildcard
# origins per the CORS spec — the browser would reject credentialed requests.
# Pinning origins also prevents any unexpected domain from making API calls
# in the event of a DNS rebind or proxy misconfiguration.
ALLOWED_ORIGINS = _load_allowed_origins()

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*", "X-Upload-Timeout", "X-Requested-With"],
    expose_headers=["X-Processing-Timeout", "X-Actual-Timeout"],
)

app.include_router(analysis_router)
app.include_router(datasets_router)
app.include_router(files_router)
app.include_router(health_router, prefix="/api/v1")
app.include_router(jobs_router)
app.include_router(models_router)
