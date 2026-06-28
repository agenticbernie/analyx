"use client";

import { motion } from "framer-motion";
import { BookOpen, Sparkles } from "lucide-react";

interface IntegrityBadgeProps {
  hasCitation: boolean;
  citationText?: string;
  /** When true, always show the badge even for cited text */
  showAll?: boolean;
}

export function IntegrityBadge({
  hasCitation,
  citationText,
  showAll,
}: IntegrityBadgeProps) {
  const isVisible = !hasCitation || showAll;

  if (!isVisible) return null;

  return (
    <motion.span
      initial={{ opacity: 0, scale: 0.9 }}
      animate={{ opacity: 1, scale: 1 }}
      className={`group relative inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[10px] font-medium leading-tight ${
        hasCitation
          ? "bg-emerald-100 text-emerald-700 dark:bg-emerald-900/40 dark:text-emerald-300"
          : "bg-amber-100 text-amber-700 dark:bg-amber-900/40 dark:text-amber-300"
      }`}
    >
      {hasCitation ? (
        <BookOpen className="h-3 w-3" />
      ) : (
        <Sparkles className="h-3 w-3" />
      )}
      <span>{hasCitation ? "Cited" : "AI Synthesized"}</span>

      {citationText && (
        <div className="absolute bottom-full left-1/2 z-10 mb-1 hidden w-max max-w-48 -translate-x-1/2 rounded-lg bg-zinc-900 px-2 py-1 text-[10px] leading-relaxed text-white shadow-lg group-hover:block dark:bg-zinc-100 dark:text-zinc-900">
          {citationText}
        </div>
      )}
    </motion.span>
  );
}
