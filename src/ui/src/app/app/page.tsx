"use client";

import { useRef, useEffect, useCallback, useState } from "react";
import { Settings, Plus } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useStore } from "@/store";
import { useToastStore } from "@/store/toastStore";
import {
  useDatasetPreview,
  useCreateAnalyzeWithRetryJob,
  useJob,
  useJobEvents,
  useJobResult,
} from "@/hooks/useApi";
import { saveActiveJob, isTerminalJobStatus, getActiveJobs } from "@/lib/jobs";
import { UploadZone } from "@/components/chat/UploadZone";
import { MessageItem } from "@/components/chat/MessageItem";
import { TypingIndicator } from "@/components/chat/TypingIndicator";
import { ChatInput } from "@/components/chat/ChatInput";

export default function AppPage() {
  const uploadedDataset = useStore((s) => s.uploadedDataset);
  const chatMessages = useStore((s) => s.chatMessages);
  const addChatMessage = useStore((s) => s.addChatMessage);
  const reset = useStore((s) => s.reset);
  const isAnalyzing = useStore((s) => s.uiState.isAnalyzing);
  const setIsAnalyzing = useStore((s) => s.setIsAnalyzing);
  const setAnalysisResults = useStore((s) => s.setAnalysisResults);
  const csvFile = useStore((s) => s.csvFile);
  const { data: preview } = useDatasetPreview(
    uploadedDataset?.dataset_id
  );
  const listRef = useRef<HTMLDivElement>(null);
  const addToast = useToastStore((s) => s.addToast);
  const autoAnalyzedRef = useRef<string | null>(null);
  const terminalHandledRef = useRef<string | null>(null);

  // Analysis job state
  const [analysisJobId, setAnalysisJobId] = useState<string | null>(null);
  const runAnalysisRef = useRef<(method: "descriptive" | "pls_sem" | "cb_sem", syntax?: string) => void>(() => {});
  const analyzeWithRetryJob = useCreateAnalyzeWithRetryJob();
  const analysisJob = useJob(analysisJobId);
  const analysisEvents = useJobEvents(analysisJobId, analysisJob.data?.status);
  const analysisResult = useJobResult(analysisJobId, analysisJob.data?.status);
  const latestEvent = analysisEvents.data?.[analysisEvents.data.length - 1];

  // Restore active job on mount
  useEffect(() => {
    const jobs = getActiveJobs();
    const preferred = jobs.find((j) =>
      ["analyze", "analyze_with_retry"].includes(j.job_type)
    );
    if (preferred?.job_id) {
      // Use setTimeout to avoid setState-in-effect lint warning
      const id = setTimeout(() => setAnalysisJobId(preferred.job_id), 0);
      return () => clearTimeout(id);
    }
  }, []);

  // Persist job updates
  useEffect(() => {
    if (!analysisJob.data) return;
    saveActiveJob({
      job_id: analysisJob.data.job_id,
      job_type: analysisJob.data.job_type,
      status: analysisJob.data.status,
      mode: analysisJob.data.mode,
      estimated_time_range: analysisJob.data.estimated_time_range,
      progress_percent: analysisJob.data.progress_percent,
      created_at: analysisJob.data.created_at,
      updated_at: analysisJob.data.updated_at,
      started_at: analysisJob.data.started_at,
      completed_at: analysisJob.data.completed_at,
      error_message: analysisJob.data.error_message,
      latest_event: latestEvent
        ? {
            stage: latestEvent.stage,
            message: latestEvent.message,
            progress_percent: latestEvent.progress_percent,
            timestamp: latestEvent.timestamp,
          }
        : undefined,
    });
  }, [analysisJob.data, latestEvent]);

  // Handle terminal job result
  useEffect(() => {
    const status = analysisJob.data?.status;
    if (
      !analysisJobId ||
      !status ||
      !isTerminalJobStatus(status) ||
      !analysisResult.data
    ) {
      return;
    }

    const key = `${analysisJobId}:${status}`;
    if (terminalHandledRef.current === key) return;
    terminalHandledRef.current = key;

    setIsAnalyzing(false);
    const payload = analysisResult.data.result as Record<string, unknown>;

    if (status === "completed" || status === "completed_with_warnings") {
      const resultPayload = payload as {
        status?: string;
        coefficients?: Record<string, number>;
        p_values?: Record<string, number>;
        fit_indices?: Record<string, number>;
        error_message?: string | null;
        execution_time_ms?: number;
      };

      const isRetryPayload =
        "final_result" in payload || "steps" in payload;
      const finalResult = isRetryPayload
        ? (payload as { final_result: typeof resultPayload }).final_result
        : resultPayload;

      if (finalResult && finalResult.coefficients) {
        const analysisResult: import("@/store").AnalysisResult = {
          status: (finalResult.status as "success" | "error") ?? "success",
          coefficients: finalResult.coefficients ?? {},
          p_values: finalResult.p_values ?? {},
          fit_indices: finalResult.fit_indices ?? {},
          error_message: finalResult.error_message ?? null,
          execution_time_ms: finalResult.execution_time_ms ?? 0,
        };
        setAnalysisResults(analysisResult);

        addChatMessage({
          id: crypto.randomUUID(),
          role: "assistant",
          text: status === "completed_with_warnings"
            ? "Analysis completed with warnings."
            : "Analysis complete. Here are the results:",
          timestamp: Date.now(),
          type: "text",
        });

        addChatMessage({
          id: crypto.randomUUID(),
          role: "assistant",
          text: "",
          timestamp: Date.now(),
          type: "sem-results",
          analysisResult,
        });
      }
    } else {
      addChatMessage({
        id: crypto.randomUUID(),
        role: "assistant",
        text: `Analysis did not complete: ${
          analysisJob.data?.error_message || latestEvent?.message || "Unknown error"
        }`,
        timestamp: Date.now(),
        type: "text",
      });
    }
  }, [
    analysisJob.data,
    analysisJobId,
    analysisResult.data,
    latestEvent,
    addChatMessage,
    setAnalysisResults,
    setIsAnalyzing,
  ]);

  useEffect(() => {
    listRef.current?.scrollTo({
      top: listRef.current.scrollHeight,
      behavior: "smooth",
    });
  }, [chatMessages, isAnalyzing]);

  /** Auto-analyze dataset after upload */
  useEffect(() => {
    if (!uploadedDataset || !preview || autoAnalyzedRef.current === uploadedDataset.dataset_id)
      return;
    autoAnalyzedRef.current = uploadedDataset.dataset_id;

    addChatMessage({
      id: crypto.randomUUID(),
      role: "assistant",
      text: "I've loaded your dataset. Here's a summary:",
      timestamp: Date.now(),
      type: "text",
    });

    addChatMessage({
      id: crypto.randomUUID(),
      role: "assistant",
      text: "",
      timestamp: Date.now(),
      type: "dataset-summary",
    });

    setIsAnalyzing(true);

    const statSummary = generateSimpleSummary(preview);

    setTimeout(() => {
      setIsAnalyzing(false);
      addChatMessage({
        id: crypto.randomUUID(),
        role: "assistant",
        text: "Here are the key insights I found:",
        timestamp: Date.now(),
        type: "text",
      });
      addChatMessage({
        id: crypto.randomUUID(),
        role: "assistant",
        text: "",
        timestamp: Date.now(),
        type: "insight",
        insight: {
          title: "Descriptive Overview",
          sections: statSummary,
          actions: [
            {
              label: "Run Full Analysis",
              onClick: () => runAnalysisRef.current("descriptive"),
            },
            {
              label: "Export",
              onClick: () => addToast({ message: "Export formats coming soon.", type: "info" }),
            },
          ],
        },
      });
    }, 1200);
  }, [uploadedDataset, preview, addChatMessage, setIsAnalyzing, addToast]);

  const handleRunAnalysis = useCallback(
    (method: "descriptive" | "pls_sem" | "cb_sem", syntax?: string) => {
      if (!csvFile || !uploadedDataset) return;
      terminalHandledRef.current = null;
      analyzeWithRetryJob.mutate(
        {
          method,
          model_syntax: syntax ?? "",
          data_file_path: csvFile,
          options: {
            dataset_id: uploadedDataset.dataset_id,
            storage_backend: uploadedDataset.storage_backend,
          },
          max_retries: method === "descriptive" ? 1 : 2,
        },
        {
          onSuccess: (job) => {
            setAnalysisJobId(job.job_id);
            saveActiveJob({
              job_id: job.job_id,
              job_type: "analyze_with_retry",
              status: job.status,
              mode: job.mode,
              estimated_time_range: job.estimated_time_range,
              local_created_at: Date.now(),
            });
            setIsAnalyzing(true);
            addChatMessage({
              id: crypto.randomUUID(),
              role: "assistant",
              text: `Analysis started (est. ${job.estimated_time_range || "~1 min"}). I'll post the results here when done.`,
              timestamp: Date.now(),
              type: "text",
            });
          },
        }
      );
    },
    [analyzeWithRetryJob, csvFile, uploadedDataset, addChatMessage, setIsAnalyzing]
  );

  // Sync ref so effects can access latest handleRunAnalysis
  useEffect(() => {
    runAnalysisRef.current = handleRunAnalysis;
  }, [handleRunAnalysis]);

  const handleExport = useCallback(() => {
    addToast({ message: "Export formats: SPSS, Stata, AMOS, APA — coming in Phase 5.", type: "info" });
  }, [addToast]);

  const handleOpenModel = useCallback(() => {
    window.location.href = "/app/model";
  }, []);

  return (
    <div className="flex h-full flex-col">
      {/* Top bar */}
      <header className="flex h-14 shrink-0 items-center justify-between border-b border-border-primary px-6">
        <div className="flex items-center gap-3">
          <span className="flex h-7 w-7 items-center justify-center rounded-md bg-accent text-xs font-bold text-white">
            B
          </span>
          <span className="text-sm font-semibold">Bernorix</span>
          {uploadedDataset && (
            <>
              <span className="text-text-tertiary">/</span>
              <span className="truncate text-sm text-text-secondary max-w-48">
                {uploadedDataset.filename}
              </span>
            </>
          )}
          {isAnalyzing && (
            <span className="flex items-center gap-1.5 rounded-full bg-accent-subtle px-3 py-1 text-xs text-accent">
              <span className="h-1.5 w-1.5 rounded-full bg-accent animate-pulse" />
              Processing
            </span>
          )}
        </div>
        <div className="flex items-center gap-2">
          <Button
            variant="ghost"
            size="sm"
            onClick={() => {
              reset();
              autoAnalyzedRef.current = null;
              terminalHandledRef.current = null;
              setAnalysisJobId(null);
              addToast({ message: "Started a new session.", type: "info" });
            }}
          >
            <Plus className="mr-1 h-4 w-4" />
            New
          </Button>
          <Button variant="ghost" size="icon">
            <Settings className="h-4 w-4" />
          </Button>
        </div>
      </header>

      {/* Conversation */}
      <div ref={listRef} className="flex-1 overflow-y-auto">
        <div className="mx-auto max-w-3xl px-6 py-8">
          {!uploadedDataset ? (
            <UploadZone />
          ) : (
            <div className="space-y-6">
              {chatMessages.map((msg) => (
                <MessageItem
                  key={msg.id}
                  message={msg}
                  onExport={handleExport}
                  onOpenModel={handleOpenModel}
                />
              ))}
              {isAnalyzing && (
                <div className="space-y-2">
                  <div className="text-xs font-medium text-text-tertiary">
                    Bernorix is analyzing
                  </div>
                  <TypingIndicator />
                </div>
              )}
            </div>
          )}
        </div>
      </div>

      {/* Input */}
      <div className="shrink-0 border-t border-border-primary px-6 py-4">
        <ChatInput onRunAnalysis={handleRunAnalysis} />
      </div>
    </div>
  );
}

function generateSimpleSummary(preview: {
  columns: { name: string; inferred_type: string }[];
  preview_rows: Record<string, unknown>[];
}) {
  const sections: import("@/store").InsightSection[] = [];

  const numericCols = preview.columns.filter(
    (c) =>
      c.inferred_type.toLowerCase().includes("int") ||
      c.inferred_type.toLowerCase().includes("float") ||
      c.inferred_type.toLowerCase().includes("number")
  );
  const catCols = preview.columns.filter(
    (c) =>
      c.inferred_type.toLowerCase().includes("str") ||
      c.inferred_type.toLowerCase().includes("text") ||
      c.inferred_type.toLowerCase().includes("obj") ||
      c.inferred_type.toLowerCase().includes("cat")
  );

  if (numericCols.length > 0) {
    sections.push({
      type: "stat",
      body: "Numeric columns detected",
      value: `${numericCols.length} columns`,
    });
    sections.push({
      type: "text",
      body: `Found ${numericCols.map((c) => c.name).join(", ")}. These can be used for correlation and SEM analysis.`,
    });
  }

  if (catCols.length > 0) {
    sections.push({
      type: "stat",
      body: "Categorical columns detected",
      value: `${catCols.length} columns`,
    });
  }

  sections.push({
    type: "text",
    body: `Dataset has ${preview.columns.length} columns with ${preview.preview_rows.length}+ rows. What would you like to explore?`,
  });

  return sections;
}