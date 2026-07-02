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
  useUploadResearchFile,
} from "@/hooks/useApi";
import { useModelStore } from "@/store/modelStore";
import {
  isDiagramPayload,
  isTerminalJobStatus,
  saveActiveJob,
} from "@/lib/jobs";

const PDF_MAX_SIZE = 10 * 1024 * 1024;
const DATASET_MAX_SIZE = 25 * 1024 * 1024;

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
  const setUploadedDataset = useStore((s) => s.setUploadedDataset);
  const setUIState = useStore((s) => s.setUIState);
  const selectedModelOption = useModelStore((s) => s.selectedModelOption);
  const t0 = useRef(0);
  const uploadResearchFile = useUploadResearchFile();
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
      const lower = file.name.toLowerCase();
      const isPdf = lower.endsWith(".pdf");
      const isDataset = lower.endsWith(".csv") || lower.endsWith(".xls") || lower.endsWith(".xlsx");

      if (!isPdf && !isDataset) {
        const msg = "Only PDF, CSV, XLS, and XLSX files are accepted.";
        setError(msg);
        addToast({ message: msg, type: "error" });
        return;
      }

      const maxSize = isPdf ? PDF_MAX_SIZE : DATASET_MAX_SIZE;
      if (file.size > maxSize) {
        const msg = `File exceeds the ${maxSize / (1024 * 1024)} MB limit.`;
        setError(msg);
        addToast({ message: msg, type: "error" });
        return;
      }

      const timeout = calcTotalUploadTimeout(file.size);
      setIsUploading(true);
      t0.current = Date.now();
      setProgress({
        estimatedMs: timeout,
        elapsedMs: 0,
        percent: 5,
        label: isPdf
          ? "Uploading research file and starting paper ingestion..."
          : "Uploading research file for dataset analysis...",
      });

      const form = new FormData();
      form.append("file", file);

      try {
        const uploadResponse = await uploadResearchFile.mutateAsync({
          formData: form,
          timeoutMs: timeout,
          onUploadProgress: (percent) =>
            setProgress((current) =>
              current
                ? {
                    ...current,
                    percent: Math.max(current.percent, percent),
                    elapsedMs: Date.now() - t0.current,
                  }
                : current
            ),
        });

        if (uploadResponse.file_type === "dataset") {
          setUploadedDataset(uploadResponse);
          addToast({ message: `Dataset ready: ${uploadResponse.filename}`, type: "success" });
          setProgress(null);
          return;
        }

        saveActiveJob({
          job_id: uploadResponse.job_id,
          job_type: "paper_ingestion",
          status: uploadResponse.status,
          mode: "background",
          estimated_time_range: uploadResponse.estimated_time_range,
          paper_id: uploadResponse.paper_id,
          local_created_at: Date.now(),
        });

        setProgress({
          estimatedMs: timeout,
          elapsedMs: Date.now() - t0.current,
          percent: 12,
          label: "Paper uploaded. Ingesting it in the background...",
        });

        const ingestionJob = await pollJobUntilTerminal(uploadResponse.job_id, (job, latestEvent) => {
          setProgress({
            estimatedMs: timeout,
            elapsedMs: Date.now() - t0.current,
            percent: Math.max(12, job.progress_percent),
            label: latestEvent?.message || `Paper ingestion is ${job.status.replaceAll("_", " ")}.`,
          });
        });

        if (ingestionJob.status !== "completed" && ingestionJob.status !== "completed_with_warnings") {
          const msg = ingestionJob.error_message || "Paper ingestion did not complete successfully.";
          setError(msg);
          addToast({ message: msg, type: "error" });
          setProgress(null);
          return;
        }

        const { data: ingestionResultResponse } = await api.get(`/api/v1/jobs/${uploadResponse.job_id}/result`);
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
          estimatedMs: timeout,
          elapsedMs: Date.now() - t0.current,
          percent: 20,
          label: "Paper is indexed. Starting diagram extraction...",
        });

        const extractAccepted = await createExtractDiagramJob.mutateAsync({
          paper_ids: [paper.id],
          model_option: selectedModelOption,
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

        const extractJob = await pollJobUntilTerminal(extractAccepted.job_id, (job, latestEvent) => {
          setProgress({
            estimatedMs: timeout,
            elapsedMs: Date.now() - t0.current,
            percent: Math.max(20, job.progress_percent),
            label: latestEvent?.message || `Diagram extraction is ${job.status.replaceAll("_", " ")}.`,
          });
        });

        if (extractJob.status === "completed" || extractJob.status === "completed_with_warnings") {
          const { data: extractResultResponse } = await api.get(`/api/v1/jobs/${extractAccepted.job_id}/result`);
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
              message:
                "I extracted a draft path diagram from your papers. Please review variables and hypotheses before running analysis.",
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
        const isTimeout = err instanceof axios.AxiosError && err.code === "ECONNABORTED";
        const responseDetail =
          err instanceof axios.AxiosError ? err.response?.data?.detail : null;
        const serverMessage =
          typeof responseDetail === "string"
            ? responseDetail
            : responseDetail?.message || responseDetail?.detail;
        const msg = isTimeout
          ? `Upload timed out after ${formatDuration(timeout)}. Try a smaller file or try again.`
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
      pollJobUntilTerminal,
      selectedModelOption,
      setPathDiagram,
      setUIState,
      setUploadedDataset,
      uploadResearchFile,
    ]
  );

  return { upload, isUploading, error, progress };
}
