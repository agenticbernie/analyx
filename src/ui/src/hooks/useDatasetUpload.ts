"use client";

import { useCallback, useState } from "react";

import { useUploadDataset } from "@/hooks/useApi";
import { useStore } from "@/store";
import { useToastStore } from "@/store/toastStore";

const MAX_DATASET_FILE_SIZE_MB = 25;
const MAX_DATASET_FILE_SIZE = MAX_DATASET_FILE_SIZE_MB * 1024 * 1024;
const ACCEPTED_EXTENSIONS = [".csv", ".xls", ".xlsx"];

interface DatasetUploadState {
  upload: (file: File) => Promise<void>;
  isUploading: boolean;
  progressPercent: number | null;
  error: string | null;
}

export function useDatasetUpload(): DatasetUploadState {
  const [progressPercent, setProgressPercent] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const setUploadedDataset = useStore((s) => s.setUploadedDataset);
  const addToast = useToastStore((s) => s.addToast);
  const uploadDataset = useUploadDataset();

  const upload = useCallback(
    async (file: File) => {
      setError(null);

      const lower = file.name.toLowerCase();
      if (!ACCEPTED_EXTENSIONS.some((ext) => lower.endsWith(ext))) {
        const message = "Only CSV, XLS, and XLSX files are accepted.";
        setError(message);
        addToast({ message, type: "error" });
        return;
      }

      if (file.size > MAX_DATASET_FILE_SIZE) {
        const message = `File exceeds the ${MAX_DATASET_FILE_SIZE_MB} MB limit.`;
        setError(message);
        addToast({ message, type: "error" });
        return;
      }

      const formData = new FormData();
      formData.append("file", file);
      setProgressPercent(0);

      try {
        const dataset = await uploadDataset.mutateAsync({
          formData,
          onUploadProgress: (percent) => setProgressPercent(percent),
        });
        setUploadedDataset(dataset);
        setProgressPercent(100);
        addToast({ message: `Dataset ready: ${dataset.filename}`, type: "success" });
      } catch (uploadError) {
        const message =
          uploadError instanceof Error
            ? uploadError.message
            : "Dataset upload failed.";
        setError(message);
        addToast({ message, type: "error" });
      } finally {
        setTimeout(() => setProgressPercent(null), 800);
      }
    },
    [addToast, setUploadedDataset, uploadDataset]
  );

  return {
    upload,
    isUploading: uploadDataset.isPending,
    progressPercent,
    error,
  };
}
