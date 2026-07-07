"use client";

import { useState, useCallback, useRef } from "react";
import { useStore } from "@/store";
import { useToastStore } from "@/store/toastStore";
import { useUploadResearchFile } from "@/hooks/useApi";

const DATASET_MAX_SIZE = 25 * 1024 * 1024;
const ACCEPTED_EXTENSIONS = [".csv", ".xls", ".xlsx"];

function calcUploadTransferTimeout(fileSizeBytes: number): number {
  const BASE_MS = 3500;
  const THRESHOLD = 1_048_576;
  const STEP = 102_400;
  const PENALTY_MS = 350;
  if (fileSizeBytes <= THRESHOLD) return BASE_MS;
  const extra = Math.ceil((fileSizeBytes - THRESHOLD) / STEP);
  return BASE_MS + extra * PENALTY_MS;
}

function calcTotalUploadTimeout(fileSizeBytes: number): number {
  return calcUploadTransferTimeout(fileSizeBytes) + 5000;
}

function formatDuration(ms: number): string {
  if (ms < 1000) return `${ms}ms`;
  return `${(ms / 1000).toFixed(1)}s`;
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
  const addToast = useToastStore((s) => s.addToast);
  const setUploadedDataset = useStore((s) => s.setUploadedDataset);
  const t0 = useRef(0);
  const uploadResearchFile = useUploadResearchFile();

  const upload = useCallback(
    async (file: File) => {
      setError(null);
      const lower = file.name.toLowerCase();
      const isValid = ACCEPTED_EXTENSIONS.some((ext) => lower.endsWith(ext));

      if (!isValid) {
        const msg = "Only CSV, XLS, and XLSX files are accepted.";
        setError(msg);
        addToast({ message: msg, type: "error" });
        return;
      }

      if (file.size > DATASET_MAX_SIZE) {
        const msg = `File exceeds the ${DATASET_MAX_SIZE / (1024 * 1024)} MB limit.`;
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
        label: "Uploading dataset...",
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

        throw new Error("Unexpected response from server.");
      } catch (err: unknown) {
        const elapsed = Date.now() - t0.current;
        const responseDetail =
          err instanceof Error && "response" in err
            ? (err as { response?: { data?: { detail?: string } } }).response?.data?.detail
            : null;
        const msg = typeof responseDetail === "string"
          ? responseDetail
          : err instanceof Error
            ? err.message
            : "Upload failed. Please try again.";
        setError(msg);
        addToast({ message: msg, type: "error" });
        setProgress(null);
      } finally {
        setIsUploading(false);
      }
    },
    [addToast, setUploadedDataset, uploadResearchFile]
  );

  return { upload, isUploading, error, progress };
}
