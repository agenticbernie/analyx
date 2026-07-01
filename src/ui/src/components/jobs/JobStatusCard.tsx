"use client";

import { AlertTriangle, CheckCircle2, CircleDot, Clock3, Loader2, SquareTerminal, XCircle } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import type { JobEvent, JobInfo } from "@/hooks/useApi";

const STATUS_COPY: Record<string, string> = {
  queued: "Analyx has queued this research task.",
  running: "Analyx is analyzing your research in the background.",
  partial_result_available: "Preliminary results are available.",
  completed: "Analysis completed.",
  completed_with_warnings: "Analysis completed with warnings.",
  failed_recoverable: "This task needs your attention and can be retried.",
  failed: "Analysis failed.",
  cancelled: "Analysis cancelled.",
};

const TYPE_LABELS: Record<string, string> = {
  analyze: "Research analysis",
  analyze_with_retry: "Research analysis",
  extract_diagram: "Diagram extraction",
  paper_ingestion: "Paper ingestion",
};

function formatTimestamp(value?: string | null) {
  if (!value) return null;
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return null;
  return date.toLocaleString([], {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
}

function statusTone(status: JobInfo["status"]) {
  switch (status) {
    case "completed":
      return "text-emerald-600 bg-emerald-50 border-emerald-200 dark:text-emerald-300 dark:bg-emerald-950/40 dark:border-emerald-900";
    case "completed_with_warnings":
    case "failed_recoverable":
      return "text-amber-700 bg-amber-50 border-amber-200 dark:text-amber-300 dark:bg-amber-950/40 dark:border-amber-900";
    case "failed":
    case "cancelled":
      return "text-rose-700 bg-rose-50 border-rose-200 dark:text-rose-300 dark:bg-rose-950/40 dark:border-rose-900";
    default:
      return "text-blue-700 bg-blue-50 border-blue-200 dark:text-blue-300 dark:bg-blue-950/40 dark:border-blue-900";
  }
}

function StatusIcon({ status }: { status: JobInfo["status"] }) {
  switch (status) {
    case "completed":
      return <CheckCircle2 className="h-4 w-4" />;
    case "completed_with_warnings":
    case "failed_recoverable":
      return <AlertTriangle className="h-4 w-4" />;
    case "failed":
    case "cancelled":
      return <XCircle className="h-4 w-4" />;
    case "partial_result_available":
      return <SquareTerminal className="h-4 w-4" />;
    case "queued":
      return <Clock3 className="h-4 w-4" />;
    default:
      return <Loader2 className="h-4 w-4 animate-spin" />;
  }
}

export function JobStatusCard({
  job,
  events = [],
  pollingError,
  onCancel,
  onViewResult,
}: {
  job: JobInfo;
  events?: JobEvent[];
  pollingError?: boolean;
  onCancel?: () => void;
  onViewResult?: () => void;
}) {
  const latestEvent = events.at(-1);
  const label = TYPE_LABELS[job.job_type] ?? job.job_type.replaceAll("_", " ");
  const createdAt = formatTimestamp(job.created_at);
  const startedAt = formatTimestamp(job.started_at);
  const completedAt = formatTimestamp(job.completed_at);

  return (
    <Card className="overflow-hidden border-zinc-200 bg-white shadow-sm dark:border-zinc-800 dark:bg-zinc-950">
      <CardContent className="space-y-3 p-4">
        <div className="flex items-start justify-between gap-3">
          <div className="space-y-2">
            <div className="flex items-center gap-2">
              <div className={`inline-flex items-center gap-1 rounded-full border px-2 py-1 text-[11px] font-medium ${statusTone(job.status)}`}>
                <StatusIcon status={job.status} />
                <span className="capitalize">{job.status.replaceAll("_", " ")}</span>
              </div>
              <span className="text-[11px] uppercase tracking-[0.18em] text-zinc-400">
                {label}
              </span>
            </div>
            <div>
              <p className="text-sm font-medium text-zinc-900 dark:text-zinc-100">
                {STATUS_COPY[job.status]}
              </p>
              <p className="mt-1 text-xs text-zinc-500 dark:text-zinc-400">
                {pollingError
                  ? "Could not refresh job status. Retrying…"
                  : latestEvent?.message || "Waiting for the worker to pick up the job."}
              </p>
            </div>
          </div>

          <div className="text-right text-[11px] text-zinc-500 dark:text-zinc-400">
            <p>{job.progress_percent}%</p>
            {job.estimated_time_range ? <p>{job.estimated_time_range}</p> : null}
          </div>
        </div>

        <div className="space-y-2">
          <div className="h-1.5 overflow-hidden rounded-full bg-zinc-200 dark:bg-zinc-800">
            <div
              className="h-full rounded-full bg-zinc-900 transition-all dark:bg-zinc-100"
              style={{ width: `${Math.min(100, Math.max(0, job.progress_percent))}%` }}
            />
          </div>

          <div className="grid gap-2 text-[11px] text-zinc-500 dark:text-zinc-400 sm:grid-cols-3">
            <div className="flex items-center gap-1.5">
              <CircleDot className="h-3 w-3" />
              <span>{createdAt ? `Created ${createdAt}` : "Created just now"}</span>
            </div>
            {startedAt ? (
              <div className="flex items-center gap-1.5">
                <Loader2 className="h-3 w-3" />
                <span>Started {startedAt}</span>
              </div>
            ) : null}
            {completedAt ? (
              <div className="flex items-center gap-1.5">
                <CheckCircle2 className="h-3 w-3" />
                <span>Finished {completedAt}</span>
              </div>
            ) : null}
          </div>
        </div>

        {events.length > 0 ? (
          <div className="space-y-2 rounded-xl border border-zinc-200 bg-zinc-50/80 p-3 dark:border-zinc-800 dark:bg-zinc-900/80">
            {events.slice(-3).map((event) => (
              <div key={event.id} className="flex items-start gap-2 text-xs">
                <div className="mt-1 h-1.5 w-1.5 rounded-full bg-zinc-400" />
                <div className="min-w-0">
                  <p className="text-zinc-700 dark:text-zinc-200">{event.message}</p>
                  <p className="mt-0.5 text-[11px] uppercase tracking-[0.14em] text-zinc-400">
                    {event.stage.replaceAll("_", " ")}
                  </p>
                </div>
              </div>
            ))}
          </div>
        ) : null}

        {job.error_message ? (
          <div
            className={`rounded-xl border px-3 py-2 text-xs ${
              job.status === "failed_recoverable"
                ? "border-amber-200 bg-amber-50 text-amber-800 dark:border-amber-900 dark:bg-amber-950/40 dark:text-amber-200"
                : "border-rose-200 bg-rose-50 text-rose-800 dark:border-rose-900 dark:bg-rose-950/40 dark:text-rose-200"
            }`}
          >
            {job.status === "failed_recoverable"
              ? "Analyx could not complete this step, but the job can be retried or adjusted. "
              : "This job failed. Please check file format, input data, or try again. "}
            {job.error_message}
          </div>
        ) : null}

        <div className="flex items-center justify-end gap-2">
          {job.status === "queued" && onCancel ? (
            <Button size="sm" variant="outline" onClick={onCancel} className="h-8">
              Cancel
            </Button>
          ) : null}
          {onViewResult ? (
            <Button
              size="sm"
              variant="outline"
              disabled={!["completed", "completed_with_warnings", "failed_recoverable", "failed"].includes(job.status)}
              onClick={onViewResult}
              className="h-8"
            >
              View result
            </Button>
          ) : null}
        </div>
      </CardContent>
    </Card>
  );
}
