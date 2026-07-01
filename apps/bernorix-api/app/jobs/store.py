import json
import logging
import os
import sys
import threading
import uuid
from abc import ABC, abstractmethod
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any

from app.jobs.d1_client import D1Client
from app.jobs.schemas import Job, JobEvent

logger = logging.getLogger(__name__)

TERMINAL_JOB_STATUSES = {
    "completed",
    "completed_with_warnings",
    "failed_recoverable",
    "failed",
    "cancelled",
}


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class JobStore(ABC):
    @abstractmethod
    def create_job(
        self,
        job_type: str,
        request_payload: dict[str, Any],
        mode: str = "background",
        estimated_time_range: str | None = None,
    ) -> Job:
        raise NotImplementedError

    @abstractmethod
    def get_job(self, job_id: str) -> Job | None:
        raise NotImplementedError

    @abstractmethod
    def list_jobs(self, limit: int = 50) -> list[Job]:
        raise NotImplementedError

    @abstractmethod
    def claim_next_job(self) -> Job | None:
        raise NotImplementedError

    @abstractmethod
    def update_job_status(
        self,
        job_id: str,
        status: str,
        progress_percent: int | None = None,
        result_summary: Any = None,
        result_artifact_key: str | None = None,
        error: str | None = None,
    ) -> None:
        raise NotImplementedError

    @abstractmethod
    def append_event(
        self,
        job_id: str,
        stage: str,
        message: str,
        progress_percent: int,
    ) -> None:
        raise NotImplementedError

    @abstractmethod
    def get_events(self, job_id: str) -> list[JobEvent]:
        raise NotImplementedError

    @abstractmethod
    def cancel_job(self, job_id: str) -> bool:
        raise NotImplementedError


class InMemoryJobStore(JobStore):
    def __init__(self) -> None:
        self._jobs: dict[str, Job] = {}
        self._events: dict[str, list[JobEvent]] = defaultdict(list)
        self._lock = threading.Lock()
        self._next_event_id = 1

    def create_job(
        self,
        job_type: str,
        request_payload: dict[str, Any],
        mode: str = "background",
        estimated_time_range: str | None = None,
    ) -> Job:
        now = utc_now_iso()
        job = Job(
            job_id=uuid.uuid4().hex,
            job_type=job_type,
            status="queued",
            progress_percent=0,
            mode=mode,
            estimated_time_range=estimated_time_range,
            request_payload=request_payload,
            created_at=now,
            updated_at=now,
        )
        with self._lock:
            self._jobs[job.job_id] = job
        return job

    def get_job(self, job_id: str) -> Job | None:
        with self._lock:
            job = self._jobs.get(job_id)
            return job.model_copy(deep=True) if job else None

    def list_jobs(self, limit: int = 50) -> list[Job]:
        with self._lock:
            return [
                job.model_copy(deep=True)
                for job in sorted(
                    self._jobs.values(),
                    key=lambda item: item.created_at,
                    reverse=True,
                )[:limit]
            ]

    def claim_next_job(self) -> Job | None:
        with self._lock:
            queued_jobs = sorted(
                (job for job in self._jobs.values() if job.status == "queued"),
                key=lambda item: item.created_at,
            )
            if not queued_jobs:
                return None
            job = queued_jobs[0]
            now = utc_now_iso()
            job.status = "running"
            job.progress_percent = max(job.progress_percent, 1)
            job.updated_at = now
            job.started_at = job.started_at or now
            return job.model_copy(deep=True)

    def update_job_status(
        self,
        job_id: str,
        status: str,
        progress_percent: int | None = None,
        result_summary: Any = None,
        result_artifact_key: str | None = None,
        error: str | None = None,
    ) -> None:
        with self._lock:
            job = self._jobs[job_id]
            job.status = status
            job.updated_at = utc_now_iso()
            if status == "running":
                job.started_at = job.started_at or job.updated_at
            if status in TERMINAL_JOB_STATUSES:
                job.completed_at = job.updated_at
            if progress_percent is not None:
                job.progress_percent = progress_percent
            if result_summary is not None:
                job.result_summary = result_summary
            if result_artifact_key is not None:
                job.result_artifact_key = result_artifact_key
            if error is not None:
                job.error_message = error

    def append_event(
        self,
        job_id: str,
        stage: str,
        message: str,
        progress_percent: int,
    ) -> None:
        with self._lock:
            event = JobEvent(
                id=self._next_event_id,
                job_id=job_id,
                timestamp=utc_now_iso(),
                stage=stage,
                message=message,
                progress_percent=progress_percent,
            )
            self._next_event_id += 1
            self._events[job_id].append(event)

    def get_events(self, job_id: str) -> list[JobEvent]:
        with self._lock:
            return [event.model_copy(deep=True) for event in self._events.get(job_id, [])]

    def cancel_job(self, job_id: str) -> bool:
        with self._lock:
            job = self._jobs.get(job_id)
            if not job or job.status != "queued":
                return False
            job.status = "cancelled"
            job.updated_at = utc_now_iso()
            job.completed_at = job.updated_at
            return True


class D1JobStore(JobStore):
    def __init__(self, client: D1Client) -> None:
        self._client = client

    def create_job(
        self,
        job_type: str,
        request_payload: dict[str, Any],
        mode: str = "background",
        estimated_time_range: str | None = None,
    ) -> Job:
        job_id = uuid.uuid4().hex
        now = utc_now_iso()
        request_json = json.dumps(request_payload, ensure_ascii=False)
        self._client.execute(
            """
            INSERT INTO jobs (
                job_id, job_type, status, progress_percent, mode, estimated_time_range,
                request_json, created_at, updated_at
            )
            VALUES (?, ?, 'queued', 0, ?, ?, ?, ?, ?)
            """,
            [job_id, job_type, mode, estimated_time_range, request_json, now, now],
        )
        return self.get_job(job_id)  # type: ignore[return-value]

    def get_job(self, job_id: str) -> Job | None:
        statement = self._client.execute(
            "SELECT * FROM jobs WHERE job_id = ? LIMIT 1",
            [job_id],
        )
        rows = statement.get("results") or []
        if not rows:
            return None
        return self._row_to_job(rows[0])

    def list_jobs(self, limit: int = 50) -> list[Job]:
        statement = self._client.execute(
            "SELECT * FROM jobs ORDER BY created_at DESC LIMIT ?",
            [limit],
        )
        return [self._row_to_job(row) for row in statement.get("results") or []]

    def claim_next_job(self) -> Job | None:
        statement = self._client.execute(
            """
            SELECT job_id, updated_at
            FROM jobs
            WHERE status = 'queued'
            ORDER BY created_at ASC
            LIMIT 1
            """
        )
        rows = statement.get("results") or []
        if not rows:
            return None

        job_id = rows[0]["job_id"]
        now = utc_now_iso()
        update = self._client.execute(
            """
            UPDATE jobs
            SET status = 'running',
                progress_percent = CASE
                    WHEN progress_percent < 1 THEN 1
                    ELSE progress_percent
                END,
                started_at = COALESCE(started_at, ?),
                updated_at = ?
            WHERE job_id = ? AND status = 'queued'
            """,
            [now, now, job_id],
        )
        meta = update.get("meta") or {}
        changes = meta.get("changes")
        if changes in (0, "0"):
            return None

        claimed = self.get_job(job_id)
        if claimed and claimed.status == "running" and claimed.updated_at == now:
            return claimed
        return None

    def update_job_status(
        self,
        job_id: str,
        status: str,
        progress_percent: int | None = None,
        result_summary: Any = None,
        result_artifact_key: str | None = None,
        error: str | None = None,
    ) -> None:
        fields = ["status = ?", "updated_at = ?"]
        params: list[Any] = [status, utc_now_iso()]

        if status == "running":
            fields.append("started_at = COALESCE(started_at, ?)")
            params.append(params[1])

        if status in TERMINAL_JOB_STATUSES:
            fields.append("completed_at = ?")
            params.append(params[1])

        if progress_percent is not None:
            fields.append("progress_percent = ?")
            params.append(progress_percent)

        if result_summary is not None:
            fields.append("result_summary_json = ?")
            params.append(json.dumps(result_summary, ensure_ascii=False))

        if result_artifact_key is not None:
            fields.append("result_artifact_key = ?")
            params.append(result_artifact_key)

        if error is not None:
            fields.append("error_message = ?")
            params.append(error)

        params.append(job_id)
        sql = f"UPDATE jobs SET {', '.join(fields)} WHERE job_id = ?"
        self._client.execute(sql, params)

    def append_event(
        self,
        job_id: str,
        stage: str,
        message: str,
        progress_percent: int,
    ) -> None:
        self._client.execute(
            """
            INSERT INTO job_events (job_id, timestamp, stage, message, progress_percent)
            VALUES (?, ?, ?, ?, ?)
            """,
            [job_id, utc_now_iso(), stage, message, progress_percent],
        )

    def get_events(self, job_id: str) -> list[JobEvent]:
        statement = self._client.execute(
            """
            SELECT id, job_id, timestamp, stage, message, progress_percent
            FROM job_events
            WHERE job_id = ?
            ORDER BY id ASC
            """,
            [job_id],
        )
        return [JobEvent.model_validate(row) for row in statement.get("results") or []]

    def cancel_job(self, job_id: str) -> bool:
        now = utc_now_iso()
        result = self._client.execute(
            """
            UPDATE jobs
            SET status = 'cancelled',
                updated_at = ?,
                completed_at = ?
            WHERE job_id = ? AND status = 'queued'
            """,
            [now, now, job_id],
        )
        meta = result.get("meta") or {}
        return bool(meta.get("changes"))

    @staticmethod
    def _row_to_job(row: dict[str, Any]) -> Job:
        request_payload: Any = {}
        result_summary: Any = None
        try:
            request_payload = json.loads(row.get("request_json") or "{}")
        except json.JSONDecodeError:
            request_payload = {}
        try:
            if row.get("result_summary_json"):
                result_summary = json.loads(row["result_summary_json"])
        except json.JSONDecodeError:
            result_summary = row.get("result_summary_json")

        return Job(
            job_id=row["job_id"],
            job_type=row["job_type"],
            status=row["status"],
            progress_percent=int(row.get("progress_percent") or 0),
            mode=row.get("mode") or "background",
            estimated_time_range=row.get("estimated_time_range"),
            request_payload=request_payload,
            result_summary=result_summary,
            result_artifact_key=row.get("result_artifact_key"),
            error_message=row.get("error_message"),
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            started_at=row.get("started_at"),
            completed_at=row.get("completed_at"),
        )


def create_job_store() -> JobStore:
    backend = os.getenv("JOB_STORE_BACKEND", "memory").strip().lower()

    if backend in {"memory", "in-memory", "fake"}:
        logger.warning("Using in-memory job store.")
        return InMemoryJobStore()

    if backend != "d1":
        raise RuntimeError(f"Unsupported JOB_STORE_BACKEND: {backend}")

    account_id = os.getenv("CLOUDFLARE_ACCOUNT_ID", "")
    database_id = os.getenv("CLOUDFLARE_D1_DATABASE_ID", "")
    api_token = os.getenv("CLOUDFLARE_API_TOKEN", "")
    api_base = os.getenv("CLOUDFLARE_D1_API_BASE", "https://api.cloudflare.com/client/v4")

    if account_id and database_id and api_token:
        return D1JobStore(
            D1Client(
                account_id=account_id,
                database_id=database_id,
                api_token=api_token,
                api_base=api_base,
            )
        )

    if _is_test_context():
        logger.warning(
            "D1 credentials missing in test context; falling back to in-memory job store."
        )
        return InMemoryJobStore()

    raise RuntimeError(
        "JOB_STORE_BACKEND=d1 requires CLOUDFLARE_ACCOUNT_ID, "
        "CLOUDFLARE_D1_DATABASE_ID, and CLOUDFLARE_API_TOKEN."
    )


def _is_test_context() -> bool:
    return "pytest" in sys.modules or bool(os.getenv("PYTEST_CURRENT_TEST"))
