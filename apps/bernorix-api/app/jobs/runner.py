import logging
import os
import threading
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait

from app.jobs import get_job_store
from app.jobs.schemas import Job
from app.jobs.store import JobStore
from app.jobs.tasks import (
    RecoverableJobError,
    run_analyze_job,
    run_analyze_with_retry_job,
    run_extract_diagram_job,
    run_paper_ingestion_job,
)

logger = logging.getLogger(__name__)

JOB_WORKER_CONCURRENCY = int(os.getenv("JOB_WORKER_CONCURRENCY", "2"))
JOB_POLL_INTERVAL_SECONDS = float(os.getenv("JOB_POLL_INTERVAL_SECONDS", "1"))


def _dispatch_job(job: Job, store: JobStore) -> None:
    handlers = {
        "extract_diagram": run_extract_diagram_job,
        "analyze": run_analyze_job,
        "analyze_with_retry": run_analyze_with_retry_job,
        "paper_ingestion": run_paper_ingestion_job,
    }
    handler = handlers.get(job.job_type)
    if handler is None:
        raise RuntimeError(f"Unsupported job type: {job.job_type}")
    handler(job, store)


def _execute_claimed_job(job: Job, store: JobStore) -> None:
    logger.info("Running job job_id=%s job_type=%s", job.job_id, job.job_type)
    try:
        _dispatch_job(job, store)
    except RecoverableJobError as exc:
        logger.warning("Recoverable job failure job_id=%s: %s", job.job_id, exc)
        store.append_event(job.job_id, "failed_recoverable", str(exc), job.progress_percent)
        store.update_job_status(job.job_id, "failed_recoverable", error=str(exc))
    except Exception as exc:
        logger.exception("Job failed job_id=%s", job.job_id)
        store.append_event(job.job_id, "failed", str(exc), job.progress_percent)
        store.update_job_status(job.job_id, "failed", error=str(exc))


def run_worker_once(store: JobStore | None = None) -> bool:
    store = store or get_job_store()
    job = store.claim_next_job()
    if not job:
        return False
    _execute_claimed_job(job, store)
    return True


def run_worker_forever(
    store: JobStore | None = None,
    *,
    stop_event: threading.Event | None = None,
    concurrency: int | None = None,
    poll_interval_seconds: float | None = None,
) -> None:
    store = store or get_job_store()
    stop_event = stop_event or threading.Event()
    concurrency = concurrency or JOB_WORKER_CONCURRENCY
    poll_interval_seconds = (
        JOB_POLL_INTERVAL_SECONDS if poll_interval_seconds is None else poll_interval_seconds
    )

    logger.info(
        "Starting worker loop backend=%s concurrency=%s poll_interval_seconds=%s",
        type(store).__name__,
        concurrency,
        poll_interval_seconds,
    )

    with ThreadPoolExecutor(max_workers=concurrency) as executor:
        futures: set[Future] = set()
        while not stop_event.is_set():
            futures = {future for future in futures if not future.done()}

            while len(futures) < concurrency and not stop_event.is_set():
                job = store.claim_next_job()
                if not job:
                    break
                futures.add(executor.submit(_execute_claimed_job, job, store))

            if not futures:
                stop_event.wait(poll_interval_seconds)
                continue

            done, pending = wait(
                futures,
                timeout=poll_interval_seconds,
                return_when=FIRST_COMPLETED,
            )
            futures = set(pending)
            for future in done:
                future.result()
