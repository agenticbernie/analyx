"use client";

import { useState, useCallback } from "react";
import axios from "axios";
import { useStore, type Paper } from "@/store";
import { useToastStore } from "@/store/toastStore";

const api = axios.create({
  baseURL: process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000",
  timeout: 60000,
});

const MAX_FILE_SIZE = 10 * 1024 * 1024; // 10 MB

interface UsePaperUploadReturn {
  upload: (file: File) => Promise<void>;
  isUploading: boolean;
  error: string | null;
}

export function usePaperUpload(): UsePaperUploadReturn {
  const [isUploading, setIsUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const addPaper = useStore((s) => s.addPaper);
  const addToast = useToastStore((s) => s.addToast);

  const upload = useCallback(
    async (file: File) => {
      setError(null);

      // ── Client-side validation ──────────────────────────────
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

      // ── Upload ──────────────────────────────────────────────
      setIsUploading(true);
      try {
        const form = new FormData();
        form.append("file", file);

        const { data } = await api.post("/api/v1/papers/upload", form);

        const paper: Paper = {
          id: data.id,
          title: data.title,
          chunksIndexed: data.chunksIndexed,
          uploadedAt: new Date(data.uploadedAt).toLocaleDateString(),
        };
        addPaper(paper);
        addToast({ message: "Paper uploaded successfully!", type: "success" });
      } catch (err: unknown) {
        const msg =
          err instanceof Error ? err.message : "Upload failed. Please try again.";
        setError(msg);
        addToast({ message: msg, type: "error" });
      } finally {
        setIsUploading(false);
      }
    },
    [addPaper, addToast],
  );

  return { upload, isUploading, error };
}
