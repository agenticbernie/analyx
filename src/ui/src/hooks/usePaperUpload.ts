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

  const setPathDiagram = useStore((s) => s.setPathDiagram);
  const setUIState = useStore((s) => s.setUIState);
  const papers = useStore((s) => s.papers);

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

        // Log the FormData entries for debugging.
        console.log("[Upload] FormData entries:");
        for (const [k, v] of form.entries()) {
          console.log(`  ${k}:`, v instanceof File ? `File(name=${v.name}, size=${v.size}, type=${v.type})` : v);
        }

        const { data } = await api.post("/api/v1/papers/upload", form);

        const paper: Paper = {
          id: data.id,
          title: data.title,
          chunksIndexed: data.chunksIndexed,
          uploadedAt: new Date(data.uploadedAt).toLocaleDateString(),
        };
        addPaper(paper);
        addToast({ message: "Paper uploaded successfully!", type: "success" });

        // ── Auto-extract path diagram ─────────────────────────
        setUIState({ isExtracting: true });
        const allPapers = useStore.getState().papers;
        const paperIds = allPapers.map((p) => p.id);
        console.log("[Extract Diagram] Calling /api/v1/agent/extract-diagram for:", { paperIds, newPaperId: data.id });
        console.log("[Extract Diagram] POST body:", JSON.stringify({ paper_ids: paperIds }));
        try {
          const { data: diagram } = await api.post("/api/v1/agent/extract-diagram", {
            paper_ids: paperIds,
          });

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
        }
      } catch (err: unknown) {
        const msg =
          err instanceof Error ? err.message : "Upload failed. Please try again.";
        setError(msg);
        addToast({ message: msg, type: "error" });
      } finally {
        setIsUploading(false);
      }
    },
    [addPaper, addToast, setPathDiagram, setUIState],
  );

  return { upload, isUploading, error };
}
