"use client";

import { useState, useCallback, useRef } from "react";
import axios from "axios";
import { useStore, type Paper } from "@/store";
import { useToastStore } from "@/store/toastStore";

const api = axios.create({
  baseURL: process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000",
});

const MAX_FILE_SIZE = 10 * 1024 * 1024; // 10 MB

// ── Dynamic timeout formulas ────────────────────────────────────

/** Group 1a: Upload transfer timeout (frontend → backend).
 *  Base 3.5s for ≤1 MB. Add 0.35s per extra 100 KB. */
function calcUploadTransferTimeout(fileSizeBytes: number): number {
  const BASE_MS = 3500;
  const THRESHOLD = 1_048_576; // 1 MB
  const STEP = 102_400;        // 100 KB
  const PENALTY_MS = 350;
  if (fileSizeBytes <= THRESHOLD) return BASE_MS;
  const extra = Math.ceil((fileSizeBytes - THRESHOLD) / STEP);
  return BASE_MS + extra * PENALTY_MS;
}

/** Group 2 (frontend mirror): chunking & embedding timeout.
 *  Matches the backend ``calc_chunking_timeout`` so the frontend knows
 *  how long the server might take.
 *  Base 60s for ≤0.4 MB. Add 20s per extra 0.1 MB. Cap at 300 s. */
function calcChunkingTimeout(fileSizeBytes: number): number {
  const BASE_MS = 60_000;
  const THRESHOLD = 419_430;  // ~0.4 MB
  const STEP = 104_857;       // ~0.1 MB
  const PENALTY_MS = 20_000;
  const MAX_MS = 300_000;
  if (fileSizeBytes <= THRESHOLD) return BASE_MS;
  const extra = Math.ceil((fileSizeBytes - THRESHOLD) / STEP);
  return Math.min(BASE_MS + extra * PENALTY_MS, MAX_MS);
}

/** Total upload request timeout: transfer time + backend processing time. */
function calcTotalUploadTimeout(fileSizeBytes: number): number {
  return calcUploadTransferTimeout(fileSizeBytes) + calcChunkingTimeout(fileSizeBytes);
}

/** Group 3: Analysis & output timeout (post-chunking).
 *  Base 8s for ≤0.5 MB context. Add 3s per extra 0.2 MB. */
function calcAnalysisTimeout(contextBytes: number): number {
  const BASE_MS = 8000;
  const THRESHOLD = 524_288;   // 0.5 MB
  const STEP = 209_715;        // 0.2 MB
  const PENALTY_MS = 3000;
  if (contextBytes <= THRESHOLD) return BASE_MS;
  const extra = Math.ceil((contextBytes - THRESHOLD) / STEP);
  return BASE_MS + extra * PENALTY_MS;
}

// ── Helpers ─────────────────────────────────────────────────────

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
  const addPaper = useStore((s) => s.addPaper);
  const addToast = useToastStore((s) => s.addToast);

  const setPathDiagram = useStore((s) => s.setPathDiagram);
  const setUIState = useStore((s) => s.setUIState);
  const t0 = useRef(0);
  const progressInterval = useRef<ReturnType<typeof setInterval> | null>(null);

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

      // ── Calculate dynamic timeouts ──────────────────────────
      const uploadTimeout = calcTotalUploadTimeout(file.size);
      const uploadTransferOnly = calcUploadTransferTimeout(file.size);
      const analysisTimeout = calcAnalysisTimeout(file.size);

      // ── Start progress tracking ─────────────────────────────
      setIsUploading(true);
      t0.current = Date.now();
      setProgress({
        estimatedMs: uploadTimeout + analysisTimeout,
        elapsedMs: 0,
        percent: 0,
        label: "Uploading & processing...",
      });
      progressInterval.current = setInterval(() => {
        const elapsed = Date.now() - t0.current;
        const estimatedTotal = uploadTimeout + analysisTimeout;
        const pct = Math.min(99, Math.round((elapsed / estimatedTotal) * 100));
        setProgress((prev) =>
          prev
            ? {
                ...prev,
                elapsedMs: elapsed,
                percent: pct,
                label:
                  pct > 80
                    ? `Almost done… (${formatDuration(elapsed)} / ~${formatDuration(estimatedTotal)})`
                    : `Processing large file… ~${formatDuration(estimatedTotal)}`,
              }
            : prev,
        );
      }, 500);

      // ── Log payload ─────────────────────────────────────────
      console.log("[Upload] file size:", file.size, "uploadTimeout(total):", uploadTimeout, "uploadTransfer:", uploadTransferOnly, "analysisTimeout:", analysisTimeout);
      const form = new FormData();
      form.append("file", file);
      for (const [k, v] of form.entries()) {
        console.log(`  ${k}:`, v instanceof File ? `File(name=${v.name}, size=${v.size}, type=${v.type})` : v);
      }

      try {
        const { data } = await api.post("/api/v1/papers/upload", form, {
          timeout: uploadTimeout,
          headers: { "X-Upload-Timeout": String(uploadTimeout) },
        });

        clearInterval(progressInterval.current!);
        progressInterval.current = null;

        if (data.warning || !data.chunksIndexed) {
          const msg =
            data.warning ||
            "The PDF uploaded, but no searchable text was indexed. Try a text-based PDF.";
          setError(msg);
          addToast({ message: msg, type: "error" });
          setProgress(null);
          return;
        }

        const paper: Paper = {
          id: data.id,
          title: data.title,
          chunksIndexed: data.chunksIndexed,
          uploadedAt: new Date(data.uploadedAt).toLocaleDateString(),
        };
        addPaper(paper);
        addToast({ message: "Paper uploaded successfully!", type: "success" });

        // ── Update progress for analysis phase ────────────────
        setProgress((prev) =>
          prev ? { ...prev, label: `Extracting diagram… ~${formatDuration(analysisTimeout)}` } : prev,
        );

        // ── Auto-extract path diagram ─────────────────────────
        setUIState({ isExtracting: true });
        const allPapers = useStore.getState().papers;
        const paperIds = allPapers.map((p) => p.id);
        console.log("[Extract Diagram] POST body:", JSON.stringify({ paper_ids: paperIds }));

        try {
          const { data: diagram } = await api.post(
            "/api/v1/agent/extract-diagram",
            { paper_ids: paperIds },
            { timeout: analysisTimeout },
          );

          console.log("[Extract Diagram] Response:", diagram);

          if (diagram?.warning) {
            addToast({ message: diagram.warning, type: "info" });
          }

          if (diagram?.nodes?.length > 0 || diagram?.edges?.length > 0) {
            setPathDiagram({
              nodes: diagram.nodes ?? [],
              edges: diagram.edges ?? [],
            });
            addToast({
              message: `Extracted ${diagram.nodes.length} variables from paper.`,
              type: "success",
            });
          } else if (!diagram?.warning) {
            addToast({
              message: "No variables found automatically. Drag nodes to build your diagram manually.",
              type: "info",
            });
          }
        } catch (err) {
          console.error("[Extract Diagram] Network error:", err);
          addToast({
            message: "Auto-extraction unavailable. Add variables manually on the diagram canvas.",
            type: "info",
          });
        } finally {
          setUIState({ isExtracting: false });
          setProgress(null);
        }
      } catch (err: unknown) {
        clearInterval(progressInterval.current!);
        progressInterval.current = null;
        const elapsed = Date.now() - t0.current;
        console.error("[Upload] Failed after", elapsed, "ms (timeout was", uploadTimeout, "ms)");
        const isTimeout = err instanceof axios.AxiosError && err.code === "ECONNABORTED";
        const responseDetail =
          err instanceof axios.AxiosError
            ? err.response?.data?.detail
            : null;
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
        setIsUploading(false);
      }
    },
    [addPaper, addToast, setPathDiagram, setUIState],
  );

  return { upload, isUploading, error, progress };
}
