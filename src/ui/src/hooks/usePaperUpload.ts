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
  isTerminalJobStatus,
} from "@/hooks/useApi";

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

  const pollJobUntilTerminal = useCallback(
    async (jobId: string, onUpdate: (job: Job, latestEvent?: JobEvent) => void) => {
      while (true) {
        const [{ data: job }, { data: events }] = await Promise.all([
          api.get(`/api/v1/jobs/${jobId}`),
          api.get(`/api/v1/jobs/${jobId}/events`),
        ]);
        const latestEvent = (events as JobEvent[]).at(-1);
        onUpdate(job as Job, latestEvent);
        if (isTerminalJobStatus((job as Job).status)) {
          return job as Job;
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
        const { data } = await api.post("/api/v1/jobs/papers/upload", form, {
          timeout: uploadTimeout,
          headers: { "X-Upload-Timeout": String(uploadTimeout) },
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
          label: "Extracting the paper diagram in the background...",
        });

        const { data: extractAccepted } = await api.post("/api/v1/jobs/extract-diagram", {
          paper_ids: [paper.id],
        });

        const extractJob = await pollJobUntilTerminal(
          extractAccepted.job_id as string,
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
          const diagram = (extractResultResponse as JobResultResponse).result as {
            nodes?: { id: string; label: string; type: "INDEPENDENT" | "MEDIATOR" | "DEPENDENT" | "CONTROL" }[];
            edges?: { source_id: string; target_id: string; hypothesis_label: string }[];
            warning?: string;
          } | null;

          if (diagram?.warning) {
            addToast({ message: diagram.warning, type: "info" });
          }

          if (diagram?.nodes?.length || diagram?.edges?.length) {
            setPathDiagram({
              nodes: diagram.nodes ?? [],
              edges: diagram.edges ?? [],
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
    [addPaper, addToast, pollJobUntilTerminal, setPathDiagram, setUIState]
  );

  return { upload, isUploading, error, progress };
}
