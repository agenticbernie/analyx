"use client";

import { useState, useCallback, useRef } from "react";
import axios from "axios";
import { useStore, type Paper } from "@/store";
import { useToastStore } from "@/store/toastStore";
import {
  api,
  type Job,
  type JobEvent,
  type JobResultResponse,
  useCreateExtractDiagramJob,
  useCreatePaperUploadJob,
} from "@/hooks/useApi";
import {
  isDiagramPayload,
  isTerminalJobStatus,
  saveActiveJob,
} from "@/lib/jobs";

const MAX_FILE_SIZE = 10 * 1024 * 1024; // 10 MB

function calcUploadTransferTimeout(fileSizeBytes: number): number {
  const BASE_MS = 3500;
  const THRESHOLD = 1_048_576;
  const STEP = 102_400;
  const PENALTY_MS = 350;
  if (fileSizeBytes <= THRESHOLD) return BASE_MS;
  const extra = Math.ceil((fileSizeBytes - THRESHOLD) / STEP);
  return BASE_MS + extra * PENALTY_MS;
}

function calcChunkingTimeout(fileSizeBytes: number): number {
  const BASE_MS = 60_000;
  const THRESHOLD = 419_430;
  const STEP = 104_857;
  const PENALTY_MS = 20_000;
  const MAX_MS = 300_000;
  if (fileSizeBytes <= THRESHOLD) return BASE_MS;
  const extra = Math.ceil((fileSizeBytes - THRESHOLD) / STEP);
  return Math.min(BASE_MS + extra * PENALTY_MS, MAX_MS);
}

function calcTotalUploadTimeout(fileSizeBytes: number): number {
  return calcUploadTransferTimeout(fileSizeBytes) + calcChunkingTimeout(fileSizeBytes);
}

function formatDuration(ms: number): string {
  if (ms < 1000) return `${ms}ms`;
  return `${(ms / 1000).toFixed(1)}s`;
}

async function sleep(ms: number) {
  await new Promise((resolve) => setTimeout(resolve, ms));
}

interface UploadProgress {
  estimatedMs: number;
  elapsedMs: number;
  percent: number;
  label: string;
}

interface UsePaperUploadReturn {
  upload: (file: File) => Promise<void>;
  isUploading: boolean;
  error: string | null;
  progress: UploadProgress | null;
}

export function usePaperUpload(): UsePaperUploadReturn {
  const [isUploading, setIsUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [progress, setProgress] = useState<UploadProgress | null>(null);
  const addPaper = useStore((s) => s.addPaper);
  const addToast = useToastStore((s) => s.addToast);
  const setPathDiagram = useStore((s) => s.setPathDiagram);
  const setUIState = useStore((s) => s.setUIState);
  const t0 = useRef(0);
  const createPaperUploadJob = useCreatePaperUploadJob();
  const createExtractDiagramJob = useCreateExtractDiagramJob();

  const pollJobUntilTerminal = useCallback(
    async (jobId: string, onUpdate: (job: Job, latestEvent?: JobEvent) => void) => {
      while (true) {
        const [{ data: job }, { data: events }] = await Promise.all([
          api.get(`/api/v1/jobs/${jobId}`),
          api.get(`/api/v1/jobs/${jobId}/events`),
        ]);
        const typedJob = job as Job;
        const latestEvent = (events as JobEvent[]).at(-1);
        saveActiveJob({
          job_id: typedJob.job_id,
          job_type: typedJob.job_type,
          status: typedJob.status,
          mode: typedJob.mode,
          estimated_time_range: typedJob.estimated_time_range,
          progress_percent: typedJob.progress_percent,
          created_at: typedJob.created_at,
          updated_at: typedJob.updated_at,
          started_at: typedJob.started_at,
          completed_at: typedJob.completed_at,
          error_message: typedJob.error_message,
          latest_event: latestEvent
            ? {
                stage: latestEvent.stage,
                message: latestEvent.message,
                progress_percent: latestEvent.progress_percent,
                timestamp: latestEvent.timestamp,
              }
            : undefined,
        });
        onUpdate(typedJob, latestEvent);
        if (isTerminalJobStatus(typedJob.status)) {
          return typedJob;
        }
        await sleep(1500);
      }
    },
    []
  );

  const upload = useCallback(
    async (file: File) => {
      setError(null);

      if (!file.name.toLowerCase().endsWith(".pdf")) {
        const msg = "Only PDF files are accepted.";
        setError(msg);
        addToast({ message: msg, type: "error" });
        return;
      }

      if (file.size > MAX_FILE_SIZE) {
        const msg = `File exceeds the ${MAX_FILE_SIZE / (1024 * 1024)} MB limit.`;
        setError(msg);
        addToast({ message: msg, type: "error" });
        return;
      }

      const uploadTimeout = calcTotalUploadTimeout(file.size);
      const uploadTransferOnly = calcUploadTransferTimeout(file.size);

      setIsUploading(true);
      t0.current = Date.now();
      setProgress({
        estimatedMs: uploadTimeout,
        elapsedMs: 0,
        percent: 5,
        label: "Uploading PDF to start a background ingestion job...",
      });

      console.log(
        "[Upload] file size:",
        file.size,
        "uploadTimeout(total):",
        uploadTimeout,
        "uploadTransfer:",
        uploadTransferOnly
      );

      const form = new FormData();
      form.append("file", file);

      try {
        const data = await createPaperUploadJob.mutateAsync({
          formData: form,
          timeoutMs: uploadTimeout,
        }, {
          onSuccess: (job) => {
            saveActiveJob({
              job_id: job.job_id,
              job_type: "paper_ingestion",
              status: job.status,
              mode: job.mode,
              estimated_time_range: job.estimated_time_range,
              paper_id: job.paper_id,
              local_created_at: Date.now(),
            });
          },
        });

        setProgress({
          estimatedMs: uploadTimeout,
          elapsedMs: Date.now() - t0.current,
          percent: 12,
          label: "Paper uploaded. Ingesting it in the background...",
        });

        const ingestionJob = await pollJobUntilTerminal(
          data.job_id as string,
          (job, latestEvent) => {
            setProgress({
              estimatedMs: uploadTimeout,
              elapsedMs: Date.now() - t0.current,
              percent: Math.max(12, job.progress_percent),
              label: latestEvent?.message || `Paper ingestion is ${job.status.replaceAll("_", " ")}.`,
            });
          }
        );

        if (ingestionJob.status !== "completed" && ingestionJob.status !== "completed_with_warnings") {
          const msg = ingestionJob.error_message || "Paper ingestion did not complete successfully.";
          setError(msg);
          addToast({ message: msg, type: "error" });
          setProgress(null);
          return;
        }

        const { data: ingestionResultResponse } = await api.get(`/api/v1/jobs/${data.job_id}/result`);
        const paperResult = (ingestionResultResponse as JobResultResponse).result as {
          id: string;
          title: string;
          chunksIndexed: number;
          uploadedAt: string;
          warning?: string;
        } | null;

        if (!paperResult?.chunksIndexed) {
          const msg =
            paperResult?.warning ||
            "The PDF uploaded, but no searchable text was indexed. Try a text-based PDF.";
          setError(msg);
          addToast({ message: msg, type: "error" });
          setProgress(null);
          return;
        }

        const paper: Paper = {
          id: paperResult.id,
          title: paperResult.title,
          chunksIndexed: paperResult.chunksIndexed,
          uploadedAt: new Date(paperResult.uploadedAt).toLocaleDateString(),
        };
        addPaper(paper);
        addToast({ message: "Paper uploaded successfully!", type: "success" });

        setUIState({ isExtracting: true });
        setProgress({
          estimatedMs: uploadTimeout,
          elapsedMs: Date.now() - t0.current,
          percent: 20,
          label: "Paper is indexed. Starting diagram extraction...",
        });

        const extractAccepted = await createExtractDiagramJob.mutateAsync({
          paper_ids: [paper.id],
        });
        saveActiveJob({
          job_id: extractAccepted.job_id,
          job_type: "extract_diagram",
          status: extractAccepted.status,
          mode: extractAccepted.mode,
          estimated_time_range: extractAccepted.estimated_time_range,
          paper_id: paper.id,
          local_created_at: Date.now(),
        });

        const extractJob = await pollJobUntilTerminal(
          extractAccepted.job_id,
          (job, latestEvent) => {
            setProgress({
              estimatedMs: uploadTimeout,
              elapsedMs: Date.now() - t0.current,
              percent: Math.max(20, job.progress_percent),
              label: latestEvent?.message || `Diagram extraction is ${job.status.replaceAll("_", " ")}.`,
            });
          }
        );

        if (extractJob.status === "completed" || extractJob.status === "completed_with_warnings") {
          const { data: extractResultResponse } = await api.get(
            `/api/v1/jobs/${extractAccepted.job_id}/result`
          );
          const diagram = (extractResultResponse as JobResultResponse).result;

          if (isDiagramPayload(diagram) && diagram.warning) {
            addToast({ message: diagram.warning, type: "info" });
          }

          if (isDiagramPayload(diagram) && (diagram.nodes?.length || diagram.edges?.length)) {
            setPathDiagram({
              nodes: diagram.nodes ?? [],
              edges: diagram.edges ?? [],
            });
            addToast({
              message: "I extracted a draft path diagram from your papers. Please review variables and hypotheses before running analysis.",
              type: "success",
            });
            addToast({
              message: `Extracted ${diagram.nodes?.length ?? 0} variables from paper.`,
              type: "success",
            });
          } else {
            addToast({
              message: "No variables found automatically. Drag nodes to build your diagram manually.",
              type: "info",
            });
          }
        } else {
          addToast({
            message:
              extractJob.error_message ||
              "Auto-extraction did not complete. Add variables manually on the diagram canvas.",
            type: "info",
          });
        }

        setProgress(null);
      } catch (err: unknown) {
        const elapsed = Date.now() - t0.current;
        console.error("[Upload] Failed after", elapsed, "ms (timeout was", uploadTimeout, "ms)");
        const isTimeout = err instanceof axios.AxiosError && err.code === "ECONNABORTED";
        const responseDetail =
          err instanceof axios.AxiosError ? err.response?.data?.detail : null;
        const serverMessage =
          typeof responseDetail === "string"
            ? responseDetail
            : responseDetail?.message || responseDetail?.detail;
        const msg = isTimeout
          ? `Upload timed out after ${formatDuration(uploadTimeout)}. Try a smaller file or try again.`
          : serverMessage
            ? String(serverMessage)
            : err instanceof Error
              ? err.message
              : "Upload failed. Please try again.";
        setError(msg);
        addToast({ message: msg, type: "error" });
        setProgress(null);
      } finally {
        setUIState({ isExtracting: false });
        setIsUploading(false);
      }
    },
    [
      addPaper,
      addToast,
      createExtractDiagramJob,
      createPaperUploadJob,
      pollJobUntilTerminal,
      setPathDiagram,
      setUIState,
    ]
  );

  return { upload, isUploading, error, progress };
}
