"use client";

import { motion } from "framer-motion";
import { ShieldCheck } from "lucide-react";
import { useStore } from "@/store";

export function IntegrityToggle() {
  const integrityMode = useStore((s) => s.uiState.integrityMode);
  const setUIState = useStore((s) => s.setUIState);

  const toggle = () => {
    setUIState({ integrityMode: !integrityMode });
  };

  return (
    <button
      type="button"
      onClick={toggle}
      className={`group flex items-center gap-2 rounded-lg border px-3 py-2 text-xs font-medium transition-all ${
        integrityMode
          ? "border-amber-300 bg-amber-50 text-amber-800 dark:border-amber-700 dark:bg-amber-950/40 dark:text-amber-200"
          : "border-zinc-200 bg-white text-zinc-500 hover:bg-zinc-50 dark:border-zinc-700 dark:bg-zinc-900 dark:text-zinc-400 dark:hover:bg-zinc-800"
      }`}
    >
      <motion.div
        animate={{ rotate: integrityMode ? [0, -10, 10, -5, 5, 0] : 0 }}
        transition={{ duration: 0.4 }}
      >
        <ShieldCheck
          className={`h-4 w-4 ${
            integrityMode
              ? "text-amber-500"
              : "text-zinc-400 group-hover:text-zinc-500"
          }`}
        />
      </motion.div>

      <span className="flex-1 text-left">Research Integrity</span>

      <span
        className={`relative inline-flex h-4 w-7 items-center rounded-full transition-colors ${
          integrityMode
            ? "bg-amber-500"
            : "bg-zinc-300 dark:bg-zinc-600"
        }`}
      >
        <motion.span
          layout
          transition={{ type: "spring", stiffness: 500, damping: 30 }}
          className={`inline-block h-3 w-3 rounded-full bg-white shadow-sm ${
            integrityMode ? "translate-x-3.5" : "translate-x-0.5"
          }`}
        />
      </span>
    </button>
  );
}
