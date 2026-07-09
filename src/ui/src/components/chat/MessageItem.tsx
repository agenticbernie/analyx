"use client";

import { motion } from "framer-motion";
import type { ChatMessage } from "@/store";
import { DatasetSummaryCard } from "./DatasetSummaryCard";
import { InsightBlock } from "@/components/insights/InsightBlock";
import { SEMResultsBlock } from "@/components/insights/SEMResultsBlock";

function parseInline(text: string) {
  const parts = text.split(/(\*\*[^*]+\*\*)/g);
  return parts.map((part, i) =>
    part.startsWith("**") && part.endsWith("**") ? (
      <strong key={i} className="font-semibold">
        {part.slice(2, -2)}
      </strong>
    ) : (
      part
    )
  );
}

function renderText(text: string) {
  return text.split("\n").map((line, i) => (
    <span key={i}>
      {i > 0 && <br />}
      {parseInline(line)}
    </span>
  ));
}

export function MessageItem({
  message,
  onExport,
  onOpenModel,
}: {
  message: ChatMessage;
  onExport?: () => void;
  onOpenModel?: () => void;
}) {
  const isUser = message.role === "user";

  if (message.type === "dataset-summary") {
    return (
      <motion.div
        initial={{ opacity: 0, y: 8 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.3, ease: [0.16, 1, 0.3, 1] }}
        className="space-y-2"
      >
        <div className="text-xs font-medium text-text-tertiary">Bernorix</div>
        <DatasetSummaryCard />
      </motion.div>
    );
  }

  if (message.type === "insight" && message.insight) {
    return (
      <motion.div
        initial={{ opacity: 0, y: 8 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.3, ease: [0.16, 1, 0.3, 1] }}
        className="space-y-2"
      >
        <div className="text-xs font-medium text-text-tertiary">Bernorix</div>
        <InsightBlock insight={message.insight} />
      </motion.div>
    );
  }

  if (message.type === "sem-results" && message.analysisResult) {
    return (
      <motion.div
        initial={{ opacity: 0, y: 8 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.3, ease: [0.16, 1, 0.3, 1] }}
        className="space-y-2"
      >
        <div className="text-xs font-medium text-text-tertiary">Bernorix</div>
        <SEMResultsBlock
          result={message.analysisResult}
          onExport={onExport}
          onOpenModel={onOpenModel}
        />
      </motion.div>
    );
  }

  return (
    <motion.div
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.2, ease: [0.16, 1, 0.3, 1] }}
      className={`flex ${isUser ? "justify-end" : "justify-start"}`}
    >
      <div
        className={`max-w-[80%] space-y-1 ${
          isUser ? "" : ""
        }`}
      >
        {!isUser && message.text && (
          <div className="text-xs font-medium text-text-tertiary">Bernorix</div>
        )}
        {message.text && (
          <div
            className={`rounded-2xl px-5 py-3 text-sm leading-relaxed whitespace-pre-wrap ${
              isUser
                ? "bg-bg-contrast text-text-inverse"
                : "bg-bg-muted text-text-primary"
            }`}
          >
            {renderText(message.text)}
          </div>
        )}
      </div>
    </motion.div>
  );
}