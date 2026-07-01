"use client";

import { useState, useRef, useEffect, useCallback } from "react";
import { motion, AnimatePresence } from "framer-motion";
import { Send, Sparkles } from "lucide-react";
import { Button } from "@/components/ui/button";
import { JobStatusCard } from "@/components/jobs/JobStatusCard";
import { useStore, type AnalysisResult as StoreAnalysisResult, type ChatMessage } from "@/store";
import {
  type AnalyzeWithRetryResponse,
  isTerminalJobStatus,
  useCreateAnalyzeWithRetryJob,
  useJob,
  useJobEvents,
  useJobResult,
} from "@/hooks/useApi";
import { SuggestionCard } from "./SuggestionCard";
import { IntegrityBadge } from "@/components/integrity/IntegrityBadge";
import { ModelSelector } from "./ModelSelector";

const suggestedCommands = [
  "Add control variable for Age",
  "Add H1: Attitude → Intention",
  "Add mediator variable for Motivation",
  "Analyze this model",
];

function parseCommand(text: string, modelSyntax?: string): string {
  const lower = text.toLowerCase().trim();

  const addVarMatch = lower.match(
    /add (a )?(control|independent|dependent|mediator) (variable )?(?:for|called|named)?\s*(.+)/i
  );
  if (addVarMatch) {
    const rawType = addVarMatch[2].toUpperCase();
    const typeMap: Record<string, "INDEPENDENT" | "MEDIATOR" | "DEPENDENT" | "CONTROL"> = {
      INDEPENDENT: "INDEPENDENT",
      DEPENDENT: "DEPENDENT",
      MEDIATOR: "MEDIATOR",
      CONTROL: "CONTROL",
    };
    const type = typeMap[rawType] ?? "CONTROL";
    const label = addVarMatch[4].trim();
    const id = `var-${label.toLowerCase().replace(/\s+/g, "-")}`;
    useStore.getState().addNode({ id, label, type });
    return `Added **${label}** as a **${rawType.toLowerCase()}** variable.`;
  }

  const addEdgeMatch = lower.match(
    /add (h\d+)[:\s]+(.+?)\s*(?:→|->|—>)\s+(.+)/i
  );
  if (addEdgeMatch) {
    const hypothesis = addEdgeMatch[1].toUpperCase();
    const sourceLabel = addEdgeMatch[2].trim();
    const targetLabel = addEdgeMatch[3].trim();
    const store = useStore.getState();
    const sourceNode = store.pathDiagram.nodes.find((n) =>
      n.label.toLowerCase() === sourceLabel.toLowerCase()
    );
    const targetNode = store.pathDiagram.nodes.find((n) =>
      n.label.toLowerCase() === targetLabel.toLowerCase()
    );
    if (sourceNode && targetNode) {
      store.addEdge({
        source_id: sourceNode.id,
        target_id: targetNode.id,
        hypothesis_label: hypothesis,
      });
      return `Added hypothesis **${hypothesis}**: ${sourceNode.label} → ${targetNode.label}.`;
    }
    return `Could not find variables "${sourceLabel}" or "${targetLabel}". Add them first.`;
  }

  if (lower.includes("analyze") || lower.includes("run")) {
    const store = useStore.getState();
    const edges = store.pathDiagram.edges;
    const nodes = store.pathDiagram.nodes;
    if (edges.length === 0 || nodes.length === 0) {
      return "Please add variables and hypotheses to the path diagram first.\n\n**Try:**\n• `Add independent variable for X`\n• `Add H1: X → Y`";
    }
    const syntax = modelSyntax || generateSyntax();
    return `__RETRY__${syntax}`;
  }

  return (
    "I can help you modify the path diagram.\n\n" +
    "**Commands:**\n" +
    '• `Add independent variable for X`\n' +
    '• `Add H1: X → Y`\n' +
    '• `Analyze this model`'
  );
}

function generateSyntax(): string {
  const store = useStore.getState();
  const edges = store.pathDiagram.edges;
  const nodes = store.pathDiagram.nodes;
  if (edges.length === 0) return "";

  const deps = new Map<string, string[]>();
  for (const edge of edges) {
    const src = nodes.find((n) => n.id === edge.source_id);
    const tgt = nodes.find((n) => n.id === edge.target_id);
    if (!src || !tgt) continue;
    const existing = deps.get(tgt.label) || [];
    existing.push(src.label);
    deps.set(tgt.label, existing);
  }
  return Array.from(deps.entries())
    .map(([dep, preds]) => `${dep} ~ ${preds.join(" + ")}`)
    .join("\n");
}

function MessageBubble({
  msg,
  onApplySuggestion,
  integrityMode,
}: {
  msg: ChatMessage;
  onApplySuggestion?: (suggestion: NonNullable<ChatMessage["suggestion"]>) => void;
  integrityMode?: boolean;
}) {
  const isUser = msg.role === "user";
  const displayText = integrityMode && !isUser ? stripCitations(msg.text) : msg.text;
  const cited = hasCitations(msg.text);

  return (
    <motion.div
      initial={{ opacity: 0, y: 8, scale: 0.97 }}
      animate={{ opacity: 1, y: 0, scale: 1 }}
      className={`space-y-2 ${isUser ? "flex justify-end" : "flex justify-start flex-col"}`}
    >
      {integrityMode && !isUser && (
        <div className="flex items-center gap-1.5">
          <IntegrityBadge hasCitation={cited} />
          {cited && (
            <span className="text-[10px] text-zinc-400">
              Sources verified
            </span>
          )}
        </div>
      )}

      <div
        className={`max-w-[85%] rounded-2xl px-4 py-2.5 text-sm leading-relaxed whitespace-pre-wrap ${
          isUser
            ? "self-end bg-zinc-900 text-white dark:bg-white dark:text-zinc-900"
            : "self-start bg-zinc-100 text-zinc-800 dark:bg-zinc-800 dark:text-zinc-200"
        } ${integrityMode && !isUser && !cited ? "ring-1 ring-amber-300 dark:ring-amber-700" : ""}`}
      >
        {displayText.split("\n").map((line, i) => (
          <span key={i}>
            {i > 0 && <br />}
            {parseInline(line)}
          </span>
        ))}
      </div>
      {msg.suggestion && onApplySuggestion && (
        <div className="max-w-[95%]">
          <SuggestionCard
            suggestion={msg.suggestion}
            onApply={() => onApplySuggestion(msg.suggestion!)}
          />
        </div>
      )}
    </motion.div>
  );
}

const citationPattern = /\[Citation:\s*(.+?),\s*(?:p\.?|Page)\s*(\d+)\]/g;

function hasCitations(text: string): boolean {
  citationPattern.lastIndex = 0;
  return citationPattern.test(text);
}

function stripCitations(text: string): string {
  return text
    .replace(citationPattern, "")
    .replace(/\s{2,}/g, " ")
    .replace(/\s+([.,;!?])/g, "$1")
    .trim();
}

function parseInline(text: string): React.ReactNode {
  const parts = text.split(/(\*\*[^*]+\*\*)/g);
  return parts.map((part, i) =>
    part.startsWith("**") && part.endsWith("**")
      ? <strong key={i} className="font-semibold">{part.slice(2, -2)}</strong>
      : part
  );
}

export function ChatInterface() {
  const [input, setInput] = useState("");
  const [analysisJobId, setAnalysisJobId] = useState<string | null>(null);
  const messages = useStore((s) => s.chatMessages);
  const addChatMessage = useStore((s) => s.addChatMessage);
  const integrityMode = useStore((s) => s.uiState.integrityMode);
  const csvFile = useStore((s) => s.csvFile);
  const setAnalysisResults = useStore((s) => s.setAnalysisResults);
  const setUIState = useStore((s) => s.setUIState);
  const listRef = useRef<HTMLDivElement>(null);
  const terminalHandledRef = useRef<string | null>(null);
  const analyzeWithRetryJob = useCreateAnalyzeWithRetryJob();
  const analysisJob = useJob(analysisJobId);
  const analysisEvents = useJobEvents(analysisJobId, analysisJob.data?.status);
  const analysisResult = useJobResult(analysisJobId, analysisJob.data?.status);
  const latestEvent = analysisEvents.data?.[analysisEvents.data.length - 1];

  useEffect(() => {
    const savedJobId = window.localStorage.getItem("analyx-active-job-id");
    if (savedJobId) {
      setAnalysisJobId(savedJobId);
    }
  }, []);

  useEffect(() => {
    if (analysisJobId) {
      window.localStorage.setItem("analyx-active-job-id", analysisJobId);
      return;
    }
    window.localStorage.removeItem("analyx-active-job-id");
  }, [analysisJobId]);

  useEffect(() => {
    listRef.current?.scrollTo({
      top: listRef.current.scrollHeight,
      behavior: "smooth",
    });
  }, [messages, latestEvent?.id]);

  useEffect(() => {
    const status = analysisJob.data?.status;
    if (!analysisJobId || !status || !isTerminalJobStatus(status) || !analysisResult.data) {
      return;
    }

    const handledKey = `${analysisJobId}:${status}`;
    if (terminalHandledRef.current === handledKey) {
      return;
    }
    terminalHandledRef.current = handledKey;

    const payload = analysisResult.data.result;

    if (status === "completed" || status === "completed_with_warnings") {
      if (payload && typeof payload === "object" && "final_result" in payload) {
        const retryResult = payload as AnalyzeWithRetryResponse;
        setAnalysisResults(retryResult.final_result as StoreAnalysisResult);
        setUIState({ activeView: "results" });

        if (!retryResult.success && retryResult.final_suggestion) {
          addChatMessage({
            id: crypto.randomUUID(),
            role: "assistant",
            text: `Analysis completed with warnings after ${retryResult.total_attempts} attempt(s). ${retryResult.final_suggestion.description}`,
            timestamp: Date.now(),
            suggestion: {
              ...retryResult.final_suggestion,
              attempt: retryResult.total_attempts,
            },
          });
        } else {
          addChatMessage({
            id: crypto.randomUUID(),
            role: "assistant",
            text: "Analyx completed the background analysis. The result is ready.",
            timestamp: Date.now(),
          });
        }
        return;
      }

      if (payload && typeof payload === "object" && "status" in payload) {
        setAnalysisResults(payload as StoreAnalysisResult);
        setUIState({ activeView: "results" });
        addChatMessage({
          id: crypto.randomUUID(),
          role: "assistant",
          text:
            status === "completed_with_warnings"
              ? "Analyx completed the background analysis with warnings. Review the result panel."
              : "Analyx completed the background analysis. The result is ready.",
          timestamp: Date.now(),
        });
      }
      return;
    }

    addChatMessage({
      id: crypto.randomUUID(),
      role: "assistant",
      text:
        analysisJob.data?.error_message ||
        latestEvent?.message ||
        "Background analysis did not complete successfully.",
      timestamp: Date.now(),
    });
  }, [
    addChatMessage,
    analysisJob.data,
    analysisJobId,
    analysisResult.data,
    latestEvent?.message,
    setAnalysisResults,
    setUIState,
  ]);

  const startBackgroundAnalysis = useCallback(
    (syntax: string) => {
      terminalHandledRef.current = null;
      analyzeWithRetryJob.mutate(
        {
          method: "pls_sem",
          model_syntax: syntax,
          data_file_path: csvFile ?? "",
          max_retries: 2,
        },
        {
          onSuccess: (job) => {
            setAnalysisJobId(job.job_id);
            addChatMessage({
              id: crypto.randomUUID(),
              role: "assistant",
              text: "Analyx has started this analysis in the background. You can leave and return later.",
              timestamp: Date.now(),
            });
          },
        }
      );
    },
    [addChatMessage, analyzeWithRetryJob, csvFile]
  );

  const handleApplySuggestion = useCallback(
    (_suggestion: NonNullable<ChatMessage["suggestion"]>) => {
      const syntax = generateSyntax();
      if (!syntax) return;
      startBackgroundAnalysis(syntax);
    },
    [startBackgroundAnalysis]
  );

  const handleSend = useCallback(() => {
    const text = input.trim();
    if (!text || analyzeWithRetryJob.isPending) return;
    setInput("");

    addChatMessage({
      id: crypto.randomUUID(),
      role: "user",
      text,
      timestamp: Date.now(),
    });

    const reply = parseCommand(text);

    if (reply.startsWith("__RETRY__")) {
      const syntax = reply.replace("__RETRY__", "");
      startBackgroundAnalysis(syntax);
      return;
    }

    setTimeout(() => {
      addChatMessage({
        id: crypto.randomUUID(),
        role: "assistant",
        text: reply,
        timestamp: Date.now(),
      });
    }, 300);
  }, [input, analyzeWithRetryJob.isPending, addChatMessage, startBackgroundAnalysis]);

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
  };

  return (
    <div className="flex flex-1 flex-col">
      <div
        ref={listRef}
        className="flex-1 space-y-3 overflow-y-auto px-4 py-4"
      >
        <AnimatePresence initial={true}>
          {messages.map((msg) => (
            <MessageBubble
              key={msg.id}
              msg={msg}
              integrityMode={integrityMode}
              onApplySuggestion={handleApplySuggestion}
            />
          ))}
        </AnimatePresence>

        {analysisJob.data && (
          <div className="px-1">
            <JobStatusCard
              job={analysisJob.data}
              latestEvent={latestEvent}
              onViewResult={() => {
                setUIState({ activeView: "results" });
                analysisResult.refetch();
              }}
            />
          </div>
        )}
      </div>

      <div className="border-t border-zinc-200 p-3 pt-2 dark:border-zinc-800">
        <ModelSelector />

        {messages.length <= 1 && (
          <div className="mb-3 flex flex-wrap gap-1.5">
            {suggestedCommands.map((cmd) => (
              <button
                key={cmd}
                onClick={() => setInput(cmd)}
                className="flex items-center gap-1 rounded-full border border-zinc-200 bg-zinc-50 px-3 py-1 text-xs text-zinc-500 transition-colors hover:bg-zinc-100 dark:border-zinc-700 dark:bg-zinc-800 dark:text-zinc-400 dark:hover:bg-zinc-700"
              >
                <Sparkles className="h-3 w-3" />
                {cmd}
              </button>
            ))}
          </div>
        )}

        <div className="flex gap-2">
          <input
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder={
              analyzeWithRetryJob.isPending
                ? "Starting background analysis..."
                : "Type a command or ask a question..."
            }
            disabled={analyzeWithRetryJob.isPending}
            className="flex-1 rounded-xl border border-zinc-200 bg-zinc-50 px-4 py-2.5 text-sm outline-none transition-colors focus:border-zinc-400 focus:bg-white dark:border-zinc-700 dark:bg-zinc-800 dark:text-zinc-100 dark:focus:border-zinc-500 dark:focus:bg-zinc-700"
          />
          <Button
            size="icon"
            onClick={handleSend}
            disabled={!input.trim() || analyzeWithRetryJob.isPending}
            className="shrink-0 rounded-xl"
          >
            <Send className="h-4 w-4" />
          </Button>
        </div>
      </div>
    </div>
  );
}
