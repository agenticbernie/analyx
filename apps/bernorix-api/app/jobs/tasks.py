import json
import logging
import os
from typing import Any

from app.agent.orchestrator import call_llm, extract_diagram_from_response
from app.agent.prompts import SYSTEM_PROMPT, build_agent_prompt
from app.agent.tools import EXTRACT_PATH_DIAGRAM
from app.core.schema import AnalysisRequest
from app.core.sdk import core
from app.jobs.schemas import Job
from app.jobs.store import JobStore
from app.services.dataset_storage import resolve_dataset_to_local_path
from app.services.analysis_workflow import (
    AnalyzeWithRetryRequest,
    run_analysis_with_retry,
)
from app.services.paper_context import retrieve_paper_context
from app.services.paper_ingestion import load_job_pdf_to_local_path, process_pdf
from app.services.r2_client import get_job_artifact, put_job_artifact

logger = logging.getLogger(__name__)

EXTRACT_DIAGRAM_CONTEXT_CHARS = int(
    os.getenv("EXTRACT_DIAGRAM_CONTEXT_CHARS", "40000")
)
EXTRACT_DIAGRAM_LLM_TIMEOUT_SECONDS = int(
    os.getenv("EXTRACT_DIAGRAM_LLM_TIMEOUT_SECONDS", "90")
)
EXTRACT_DIAGRAM_MAX_ATTEMPTS = int(
    os.getenv("EXTRACT_DIAGRAM_MAX_ATTEMPTS", "1")
)
LLM_PRIMARY_PROVIDER = os.getenv("LLM_PRIMARY_PROVIDER", "openrouter").lower()
GROQ_EXTRACT_MODEL = os.getenv("GROQ_EXTRACT_MODEL", "openai/gpt-oss-120b")
OPENROUTER_EXTRACT_FALLBACK_MODEL = os.getenv(
    "OPENROUTER_EXTRACT_FALLBACK_MODEL",
    "nvidia/nemotron-3-ultra-550b-a55b:free",
)
INLINE_RESULT_MAX_BYTES = 16_000


class RecoverableJobError(RuntimeError):
    """Raised for failures that should be surfaced as failed_recoverable."""


def _extract_diagram_prefers_groq() -> bool:
    return LLM_PRIMARY_PROVIDER == "groq" and bool(os.getenv("GROQ_API_KEY"))


def _is_recoverable_extract_error(error: str) -> bool:
    lowered = error.lower()
    return any(
        marker in lowered
        for marker in (
            "429",
            "rate limit",
            "timeout",
            "timed out",
            "provider failed",
            "unexpected response structure",
            "no valid json",
            "diagram validation failed",
            "malformed",
        )
    )


def _should_try_openrouter_fallback(error: str) -> bool:
    lowered = error.lower()
    return any(
        marker in lowered
        for marker in (
            "provider failed",
            "unexpected response structure",
            "no valid json",
            "diagram validation failed",
            "malformed",
            "timeout",
            "rate limit",
            "429",
        )
    )


def _llm_log_value(llm_log: Any, field: str, default: Any) -> Any:
    if llm_log is None:
        return default
    return getattr(llm_log, field, default)


def update_job_progress(
    store: JobStore,
    job_id: str,
    stage: str,
    message: str,
    progress_percent: int,
) -> None:
    store.append_event(job_id, stage, message, progress_percent)
    store.update_job_status(job_id, "running", progress_percent=progress_percent)


def _resolve_analysis_request_dataset(request: AnalysisRequest | AnalyzeWithRetryRequest) -> tuple[AnalysisRequest | AnalyzeWithRetryRequest, str | None]:
    options = request.options if isinstance(request.options, dict) else {}
    storage_backend = options.get("storage_backend")
    if storage_backend not in {"local", "r2"}:
        return request, None

    local_path, should_cleanup = resolve_dataset_to_local_path(
        str(storage_backend),
        request.data_file_path,
    )
    resolved_request = request.model_copy(update={"data_file_path": local_path})
    return resolved_request, local_path if should_cleanup else None


def complete_job(
    store: JobStore,
    job: Job,
    result: Any,
    *,
    status: str = "completed",
    stage: str = "completed",
    message: str = "Job completed.",
    artifact_name: str = "result.json",
) -> None:
    raw = json.dumps(result, ensure_ascii=False).encode("utf-8")
    result_summary = result
    artifact_key: str | None = None

    if len(raw) > INLINE_RESULT_MAX_BYTES:
        artifact_key = put_job_artifact(job.job_id, artifact_name, result)
        if isinstance(result, dict):
            result_summary = {
                key: value
                for key, value in result.items()
                if key
                in {"status", "success", "warning", "paper_id", "title", "chunksIndexed"}
            }
        else:
            result_summary = {"artifact_key": artifact_key}

    store.append_event(job.job_id, stage, message, 100)
    store.update_job_status(
        job.job_id,
        status,
        progress_percent=100,
        result_summary=result_summary,
        result_artifact_key=artifact_key,
    )


def run_extract_diagram_job(job: Job, store: JobStore) -> None:
    paper_ids = list(job.request_payload.get("paper_ids") or [])
    update_job_progress(store, job.job_id, "retrieving_context", "Retrieving indexed paper context.", 10)
    context, _, truncated = retrieve_paper_context(
        paper_ids,
        max_chars=EXTRACT_DIAGRAM_CONTEXT_CHARS,
    )
    if not context:
        complete_job(
            store,
            job,
            {
                "nodes": [],
                "edges": [],
                "warning": "Could not retrieve paper content from the knowledge base.",
            },
            status="completed_with_warnings",
            message="No indexed paper context was available.",
        )
        return

    update_job_progress(store, job.job_id, "preparing_prompt", "Preparing extraction prompt.", 25)
    prompt = build_agent_prompt(
        rag_context=context,
        user_query=(
            "Extract a conceptual path diagram from the literature above. "
            "Output ONLY the Abstract Logic JSON (nodes with roles and edges "
            "with hypothesis labels). Never output x/y coordinates."
        ),
    )
    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": prompt},
    ]

    use_groq = _extract_diagram_prefers_groq()
    update_job_progress(
        store,
        job.job_id,
        "calling_llm",
        (
            "Calling Groq for fast diagram extraction."
            if use_groq
            else "Calling OpenRouter for diagram extraction."
        ),
        65,
    )
    response, llm_log = call_llm(
        messages,
        model=GROQ_EXTRACT_MODEL if use_groq else OPENROUTER_EXTRACT_FALLBACK_MODEL,
        provider="groq" if use_groq else "openrouter",
        fallback_provider="openrouter" if use_groq else None,
        fallback_model=OPENROUTER_EXTRACT_FALLBACK_MODEL if use_groq else None,
        tools=[EXTRACT_PATH_DIAGRAM],
        background=True,
        timeout_seconds=EXTRACT_DIAGRAM_LLM_TIMEOUT_SECONDS,
        max_attempts=EXTRACT_DIAGRAM_MAX_ATTEMPTS,
    )
    logger.info(
        "Extract diagram LLM finished provider=%s model=%s timeout=%ss max_attempts=%d latency_ms=%.1f fallback=%s",
        _llm_log_value(llm_log, "provider_used", "unknown"),
        _llm_log_value(llm_log, "model_used", "unknown"),
        EXTRACT_DIAGRAM_LLM_TIMEOUT_SECONDS,
        EXTRACT_DIAGRAM_MAX_ATTEMPTS,
        _llm_log_value(llm_log, "latency_ms", 0.0),
        _llm_log_value(llm_log, "fallback_triggered", False),
    )
    if use_groq and _llm_log_value(llm_log, "fallback_triggered", False):
        store.append_event(
            job.job_id,
            "calling_llm",
            "Groq did not return a usable result. Trying OpenRouter fallback.",
            75,
        )

    update_job_progress(store, job.job_id, "validating_diagram", "Validating extracted diagram.", 90)
    diagram, error = extract_diagram_from_response(response)

    if (
        error
        and use_groq
        and not _llm_log_value(llm_log, "fallback_triggered", False)
        and _should_try_openrouter_fallback(error)
    ):
        store.append_event(
            job.job_id,
            "calling_llm",
            "Groq did not return a usable result. Trying OpenRouter fallback.",
            75,
        )
        response, llm_log = call_llm(
            messages,
            model=OPENROUTER_EXTRACT_FALLBACK_MODEL,
            provider="openrouter",
            tools=[EXTRACT_PATH_DIAGRAM],
            background=True,
            timeout_seconds=EXTRACT_DIAGRAM_LLM_TIMEOUT_SECONDS,
            max_attempts=1,
        )
        logger.info(
            "Extract diagram fallback finished provider=%s model=%s timeout=%ss max_attempts=%d latency_ms=%.1f fallback=%s",
            _llm_log_value(llm_log, "provider_used", "unknown"),
            _llm_log_value(llm_log, "model_used", "unknown"),
            EXTRACT_DIAGRAM_LLM_TIMEOUT_SECONDS,
            1,
            _llm_log_value(llm_log, "latency_ms", 0.0),
            _llm_log_value(llm_log, "fallback_triggered", False),
        )
        update_job_progress(store, job.job_id, "validating_diagram", "Validating extracted diagram.", 90)
        diagram, error = extract_diagram_from_response(response)

    if error:
        if _is_recoverable_extract_error(error):
            store.append_event(
                job.job_id,
                "calling_llm",
                "LLM providers failed or timed out. This job can be retried.",
                90,
            )
            raise RecoverableJobError(error)

        warning = "AI extraction failed. Add variables manually or retry with the job endpoint."
        complete_job(
            store,
            job,
            {"nodes": [], "edges": [], "warning": warning, "truncated": truncated},
            status="completed_with_warnings",
            message="Diagram extraction completed with warnings.",
        )
        return

    result = diagram or {"nodes": [], "edges": []}
    if truncated and isinstance(result, dict):
        result["warning"] = "Context was truncated to fit the background extraction budget."
    complete_job(store, job, result, artifact_name="result.json")


def run_analyze_job(job: Job, store: JobStore) -> None:
    update_job_progress(store, job.job_id, "loading_data", "Loading analysis input data.", 15)
    request = AnalysisRequest.model_validate(job.request_payload)
    resolved_request, cleanup_path = _resolve_analysis_request_dataset(request)
    try:
        update_job_progress(store, job.job_id, "running_analysis", "Running statistical analysis.", 60)
        result = core.run_analysis(resolved_request)
        update_job_progress(store, job.job_id, "validating_result", "Validating analysis result.", 90)
        complete_job(store, job, result.model_dump(mode="json"), artifact_name="result.json")
    finally:
        if cleanup_path and os.path.exists(cleanup_path):
            os.unlink(cleanup_path)


def run_analyze_with_retry_job(job: Job, store: JobStore) -> None:
    update_job_progress(store, job.job_id, "loading_data", "Loading analysis input data.", 10)
    request = AnalyzeWithRetryRequest.model_validate(job.request_payload)
    resolved_request, cleanup_path = _resolve_analysis_request_dataset(request)
    try:
        update_job_progress(store, job.job_id, "running_analysis", "Running analysis with retry loop.", 55)
        result = run_analysis_with_retry(resolved_request)
        update_job_progress(store, job.job_id, "validating_result", "Validating retry result.", 90)
        status = "completed" if result.success else "completed_with_warnings"
        complete_job(
            store,
            job,
            result.model_dump(mode="json"),
            status=status,
            message="Analysis retry workflow completed.",
        )
    finally:
        if cleanup_path and os.path.exists(cleanup_path):
            os.unlink(cleanup_path)


def run_paper_ingestion_job(job: Job, store: JobStore) -> None:
    payload = job.request_payload
    storage_backend = payload["storage_backend"]
    source_ref = payload["source_ref"]
    filename = payload["filename"]
    paper_id = payload["paper_id"]

    update_job_progress(store, job.job_id, "downloading_pdf", "Preparing PDF for ingestion.", 10)
    local_path, should_cleanup = load_job_pdf_to_local_path(storage_backend, source_ref)

    try:
        update_job_progress(store, job.job_id, "parsing_pdf", "Parsing PDF contents.", 35)
        update_job_progress(store, job.job_id, "chunking", "Chunking extracted text.", 60)
        update_job_progress(store, job.job_id, "indexing", "Indexing chunks into the knowledge store.", 85)
        metadata = process_pdf(
            local_path,
            filename,
            paper_id,
            source_path=source_ref,
            r2_key=source_ref if storage_backend == "r2" else "",
            upload_pdf_to_r2=False,
        )
        complete_job(store, job, metadata, artifact_name="result.json")
    finally:
        if should_cleanup and os.path.exists(local_path):
            os.unlink(local_path)
        if storage_backend == "local" and os.path.exists(source_ref):
            os.unlink(source_ref)


def read_job_result_payload(job: Job) -> Any:
    if job.result_artifact_key:
        return get_job_artifact(job.result_artifact_key)
    return job.result_summary
