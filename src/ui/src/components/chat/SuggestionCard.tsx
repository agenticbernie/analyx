"use client";

import { motion } from "framer-motion";
import { AlertCircle, Lightbulb, RotateCcw } from "lucide-react";
import { Button } from "@/components/ui/button";
import type { AnalysisSuggestion } from "@/store";

interface SuggestionCardProps {
  suggestion: AnalysisSuggestion;
  onApply: () => void;
  disabled?: boolean;
}

export function SuggestionCard({ suggestion, onApply, disabled }: SuggestionCardProps) {
  const confidencePct = Math.round(suggestion.confidence * 100);

  return (
    <motion.div
      initial={{ opacity: 0, y: 8, scale: 0.97 }}
      animate={{ opacity: 1, y: 0, scale: 1 }}
      className="overflow-hidden rounded-xl border border-amber-200 bg-amber-50 dark:border-amber-800 dark:bg-amber-950/30"
    >
      <div className="flex items-start gap-3 p-4 pb-3">
        <div className="mt-0.5 shrink-0 rounded-full bg-amber-100 p-1.5 dark:bg-amber-900/50">
          <Lightbulb className="h-4 w-4 text-amber-600 dark:text-amber-400" />
        </div>
        <div className="min-w-0 flex-1">
          <div className="flex items-center gap-2">
            <h4 className="text-sm font-semibold text-amber-900 dark:text-amber-200">
              {suggestion.title}
            </h4>
            <span className="shrink-0 rounded-full bg-amber-200/60 px-2 py-0.5 text-[10px] font-medium text-amber-700 dark:bg-amber-800/60 dark:text-amber-300">
              {confidencePct}% confidence
            </span>
          </div>
          <p className="mt-1 text-xs leading-relaxed text-amber-800 dark:text-amber-300">
            {suggestion.description}
          </p>
        </div>
      </div>

      <div className="border-t border-amber-200/60 px-4 py-2.5 dark:border-amber-800/60">
        <div className="flex items-center gap-2">
          <AlertCircle className="h-3.5 w-3.5 shrink-0 text-amber-500" />
          <code className="flex-1 truncate text-xs font-mono text-amber-700 dark:text-amber-300">
            {suggestion.suggested_syntax_change}
          </code>
          {suggestion.attempt && (
            <span className="shrink-0 text-[10px] text-amber-500">
              Attempt {suggestion.attempt}
            </span>
          )}
        </div>
      </div>

      <div className="border-t border-amber-200/60 px-4 py-2.5 dark:border-amber-800/60">
        <Button
          size="sm"
          variant="default"
          onClick={onApply}
          disabled={disabled}
          className="w-full gap-1.5 bg-amber-600 text-xs hover:bg-amber-700 dark:bg-amber-700 dark:hover:bg-amber-600"
        >
          <RotateCcw className="h-3.5 w-3.5" />
          Apply Suggestion & Re-run
        </Button>
      </div>
    </motion.div>
  );
}
