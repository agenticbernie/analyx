"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Clock3 } from "lucide-react";
import { JobStatusCard } from "@/components/jobs/JobStatusCard";
import {
  type Job,
  type JobInfo,
  type JobResultResponse,
  useCancelJob,
  useJob,
  useJobEvents,
  useJobResult,
} from "@/hooks/useApi";
import {
  ACTIVE_JOBS_EVENT,
  type PersistedJob,
  getActiveJobs,
  isAnalysisResultPayload,
  isAnalyzeWithRetryPayload,
  isDiagramPayload,
  isTerminalJobStatus,
  removeActiveJob,
  saveActiveJob,
} from "@/lib/jobs";
import { useStore, type AnalysisResult, type Paper } from "@/store";
import { useToastStore } from "@/store/toastStore";

function usePersistedJobs() {
  const [jobs, setJobs] = useState<PersistedJob[]>([]);

  useEffect(() => {
    const sync = () => setJobs(getActiveJobs());
    sync();

    window.addEventListener("storage", sync);
    window.addEventListener(ACTIVE_JOBS_EVENT, sync);
    return () => {
      window.removeEventListener("storage", sync);
      window.removeEventListener(ACTIVE_JOBS_EVENT, sync);
    };
  }, []);

  return jobs;
}

function TaskItem({ snapshot }: { snapshot: PersistedJob }) {
  const currentJob = useJob(snapshot.job_id);
  const currentEvents = useJobEvents(snapshot.job_id, currentJob.data?.status ?? snapshot.status);
  const currentResult = useJobResult(snapshot.job_id, currentJob.data?.status ?? snapshot.status);
  const cancelJob = useCancelJob();
  const setAnalysisResults = useStore((s) => s.setAnalysisResults);
  const setPathDiagram = useStore((s) => s.setPathDiagram);
  const addPaper = useStore((s) => s.addPaper);
  const setUIState = useStore((s) => s.setUIState);
  const addChatMessage = useStore((s) => s.addChatMessage);
  const addToast = useToastStore((s) => s.addToast);
  const appliedRef = useRef<string | null>(null);

  const job = useMemo<JobInfo>(() => {
    const live = currentJob.data as Job | undefined;
    if (live) {
      return live;
    }
    return {
      job_id: snapshot.job_id,
      job_type: snapshot.job_type,
      status: snapshot.status ?? "queued",
      progress_percent: snapshot.progress_percent ?? 0,
      mode: snapshot.mode ?? "background",
      estimated_time_range: snapshot.estimated_time_range ?? null,
      created_at: snapshot.created_at ?? new Date(snapshot.local_created_at).toISOString(),
      updated_at: snapshot.updated_at ?? snapshot.created_at ?? new Date(snapshot.local_created_at).toISOString(),
      started_at: snapshot.started_at ?? null,
      completed_at: snapshot.completed_at ?? null,
      error_message: snapshot.error_message ?? null,
    };
  }, [currentJob.data, snapshot]);

  const events = currentEvents.data ?? [];
  const latestEvent = events.at(-1);

  useEffect(() => {
    saveActiveJob({
      ...snapshot,
      ...job,
      latest_event: latestEvent
        ? {
            stage: latestEvent.stage,
            message: latestEvent.message,
            progress_percent: latestEvent.progress_percent,
            timestamp: latestEvent.timestamp,
          }
        : snapshot.latest_event,
    });
  }, [job, latestEvent, snapshot]);

  const applyResult = useCallback(
    (payload: unknown) => {
      if (isAnalyzeWithRetryPayload(payload)) {
        setAnalysisResults(payload.final_result as AnalysisResult);
        setUIState({ activeView: "results" });
        addToast({
          message: payload.success
            ? "Background analysis is ready."
            : "Background analysis completed with warnings.",
          type: payload.success ? "success" : "info",
        });
        return true;
      }

      if (isAnalysisResultPayload(payload)) {
        setAnalysisResults(payload as AnalysisResult);
        setUIState({ activeView: "results" });
        addToast({ message: "Background analysis is ready.", type: "success" });
        return true;
      }

      if (isDiagramPayload(payload)) {
        setPathDiagram({
          nodes: payload.nodes,
          edges: payload.edges,
        });
        addChatMessage({
          id: crypto.randomUUID(),
          role: "assistant",
          text: "I extracted a draft path diagram from your papers. Please review variables and hypotheses before running analysis.",
          timestamp: Date.now(),
        });
        addToast({ message: "Draft path diagram applied.", type: "success" });
        return true;
      }

      if (payload && typeof payload === "object" && "id" in payload && "chunksIndexed" in payload) {
        const paper = payload as Paper & { uploadedAt: string };
        const currentPapers = useStore.getState().papers;
        if (!currentPapers.some((entry) => entry.id === paper.id)) {
          addPaper({
            id: paper.id,
            title: paper.title,
            chunksIndexed: paper.chunksIndexed,
            uploadedAt: new Date(paper.uploadedAt).toLocaleDateString(),
          });
          addToast({ message: "Paper ingestion completed.", type: "success" });
        }
        return true;
      }

      return false;
    },
    [addChatMessage, addPaper, addToast, setAnalysisResults, setPathDiagram, setUIState]
  );

  useEffect(() => {
    if (!isTerminalJobStatus(job.status) || !currentResult.data?.result) {
      return;
    }

    const applyKey = `${job.job_id}:${job.status}:${job.updated_at}`;
    if (appliedRef.current === applyKey) {
      return;
    }
    appliedRef.current = applyKey;
    applyResult((currentResult.data as JobResultResponse).result);
  }, [applyResult, currentResult.data, job]);

  return (
    <JobStatusCard
      job={job}
      events={events}
      pollingError={currentJob.isError || currentEvents.isError}
      onCancel={
        job.status === "queued"
          ? () => {
              cancelJob.mutate(job.job_id, {
                onSuccess: () => {
                  saveActiveJob({ ...snapshot, ...job, status: "cancelled" });
                },
              });
            }
          : undefined
      }
      onViewResult={() => {
        const payload = currentResult.data?.result;
        if (payload) {
          applyResult(payload);
        }
      }}
    />
  );
}

export function BackgroundTasksSection() {
  const jobs = usePersistedJobs();
  const visibleJobs = useMemo(
    () =>
      jobs
        .filter((job) => !isTerminalJobStatus(job.status) || job.completed_at || job.error_message || job.latest_event)
        .slice(0, 4),
    [jobs]
  );

  if (visibleJobs.length === 0) {
    return (
      <section className="border-b border-zinc-200 px-4 py-3 dark:border-zinc-800">
        <div className="flex items-center gap-2">
          <Clock3 className="h-4 w-4 text-zinc-400" />
          <div>
            <p className="text-sm font-medium text-zinc-900 dark:text-zinc-100">Background Tasks</p>
            <p className="text-xs text-zinc-500 dark:text-zinc-400">
              Research tasks will appear here as they run.
            </p>
          </div>
        </div>
      </section>
    );
  }

  return (
    <section className="space-y-3 border-b border-zinc-200 px-4 py-3 dark:border-zinc-800">
      <div className="flex items-center justify-between">
        <div>
          <p className="text-sm font-medium text-zinc-900 dark:text-zinc-100">Background Tasks</p>
          <p className="text-xs text-zinc-500 dark:text-zinc-400">
            Ongoing and recent research jobs stay available after refresh.
          </p>
        </div>
        <button
          type="button"
          onClick={() => visibleJobs.filter((job) => isTerminalJobStatus(job.status)).forEach((job) => removeActiveJob(job.job_id))}
          className="text-xs text-zinc-400 transition-colors hover:text-zinc-600 dark:hover:text-zinc-200"
        >
          Clear finished
        </button>
      </div>

      <div className="space-y-3">
        {visibleJobs.map((job) => (
          <TaskItem key={job.job_id} snapshot={job} />
        ))}
      </div>
    </section>
  );
}
