from app.jobs.store import JobStore, create_job_store

_job_store: JobStore | None = None


def configure_job_store(store: JobStore | None = None) -> JobStore:
    global _job_store
    _job_store = store or create_job_store()
    return _job_store


def get_job_store() -> JobStore:
    global _job_store
    if _job_store is None:
        _job_store = create_job_store()
    return _job_store


def set_job_store(store: JobStore) -> None:
    global _job_store
    _job_store = store


def reset_job_store() -> None:
    global _job_store
    _job_store = None
