from app.jobs import configure_job_store
from app.jobs.runner import run_worker_forever


def main() -> None:
    store = configure_job_store()
    run_worker_forever(store)


if __name__ == "__main__":
    main()
