"use client";

import { useEffect, useRef, useState } from "react";
import { motion, AnimatePresence } from "framer-motion";
import { Zap, Sparkles, ChevronDown, Info, Loader2 } from "lucide-react";
import { cn } from "@/lib/utils";
import { useModelStore, type ModelConfig } from "@/store/modelStore";
import { useToastStore } from "@/store/toastStore";

const statusColor: Record<string, string> = {
  online_verified: "bg-emerald-500",
  rate_limit_prone: "bg-amber-400",
  offline: "bg-red-500",
};

const statusLabel: Record<string, string> = {
  online_verified: "Online",
  rate_limit_prone: "Rate limit risk",
  offline: "Offline",
};

function StatusDot({ status }: { status: string }) {
  return (
    <span className="relative flex h-2 w-2">
      <span
        className={cn(
          "absolute inline-flex h-full w-full animate-ping rounded-full opacity-75",
          statusColor[status] ?? "bg-zinc-400",
        )}
      />
      <span
        className={cn(
          "relative inline-flex h-2 w-2 rounded-full",
          statusColor[status] ?? "bg-zinc-400",
        )}
      />
    </span>
  );
}

function LoadingSkeleton() {
  return (
    <div className="flex items-center gap-2 animate-pulse">
      <div className="h-5 w-5 rounded-full bg-zinc-200 dark:bg-zinc-700" />
      <div className="h-3.5 w-28 rounded bg-zinc-200 dark:bg-zinc-700" />
      <div className="h-3.5 w-12 rounded bg-zinc-200 dark:bg-zinc-700" />
    </div>
  );
}

interface SelectDropdownProps {
  models: ModelConfig[];
  selectedId: string | null;
  onSelect: (id: string) => void;
  onClose: () => void;
}

function SelectDropdown({ models, selectedId, onSelect, onClose }: SelectDropdownProps) {
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const handler = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) onClose();
    };
    document.addEventListener("mousedown", handler);
    return () => document.removeEventListener("mousedown", handler);
  }, [onClose]);

  const powerModels = models.filter((m) => m.tier === "power");
  const safetyModels = models.filter((m) => m.tier === "safety_net");

  return (
    <motion.div
      ref={ref}
      initial={{ opacity: 0, y: -4, scale: 0.96 }}
      animate={{ opacity: 1, y: 0, scale: 1 }}
      exit={{ opacity: 0, y: -4, scale: 0.96 }}
      transition={{ duration: 0.15 }}
      className="absolute right-0 top-full z-50 mt-1 w-72 origin-top-right overflow-hidden rounded-xl border border-zinc-200 bg-white shadow-lg dark:border-zinc-700 dark:bg-zinc-900"
    >
      {/* Tier 1 - Power Models */}
      {powerModels.length > 0 && (
        <div>
          <div className="border-b border-zinc-100 px-3 py-1.5 text-[10px] font-semibold uppercase tracking-wider text-zinc-400 dark:border-zinc-800 dark:text-zinc-500">
            Tier 1 — Power Models
          </div>
          {powerModels.map((m) => (
            <button
              key={m.id}
              onClick={() => onSelect(m.id)}
              className={cn(
                "flex w-full items-center gap-3 border-l-2 px-3 py-2.5 text-left text-xs transition-colors hover:bg-zinc-50 dark:hover:bg-zinc-800/50",
                selectedId === m.id
                  ? "border-l-purple-500 bg-purple-50/50 dark:border-l-purple-400 dark:bg-purple-950/20"
                  : "border-l-transparent",
              )}
            >
              <StatusDot status={m.status} />
              <div className="flex-1 min-w-0">
                <div className="flex items-center gap-1.5">
                  <span className="font-medium text-zinc-800 dark:text-zinc-200">
                    {m.name}
                  </span>
                  {m.context_length && (
                    <span className="shrink-0 text-[10px] text-zinc-400">
                      {(m.context_length / 1000).toFixed(0)}K ctx
                    </span>
                  )}
                </div>
                <span className="text-[10px] text-zinc-400">{m.tag}</span>
              </div>
            </button>
          ))}
        </div>
      )}

      {/* Tier 2 - Safety Net */}
      {safetyModels.length > 0 && (
        <div className="border-t border-zinc-100 dark:border-zinc-800">
          <div className="border-b border-zinc-100 px-3 py-1.5 text-[10px] font-semibold uppercase tracking-wider text-zinc-400 dark:border-zinc-800 dark:text-zinc-500">
            🔵 Tier 2 — Safety Net
          </div>
          {safetyModels.map((m) => (
            <button
              key={m.id}
              onClick={() => onSelect(m.id)}
              className={cn(
                "flex w-full items-center gap-3 border-l-2 px-3 py-2.5 text-left text-xs transition-colors hover:bg-zinc-50 dark:hover:bg-zinc-800/50",
                selectedId === m.id
                  ? "border-l-blue-500 bg-blue-50/50 dark:border-l-blue-400 dark:bg-blue-950/20"
                  : "border-l-transparent",
              )}
            >
              <StatusDot status={m.status} />
              <div className="flex-1 min-w-0">
                <div className="flex items-center gap-1.5">
                  <span className="font-medium text-zinc-800 dark:text-zinc-200">
                    {m.name}
                  </span>
                  {m.context_length && (
                    <span className="shrink-0 text-[10px] text-zinc-400">
                      {(m.context_length / 1000).toFixed(0)}K ctx
                    </span>
                  )}
                </div>
                <span className="text-[10px] text-zinc-400">{m.tag}</span>
              </div>
            </button>
          ))}
        </div>
      )}
    </motion.div>
  );
}

export function ModelSelector() {
  const {
    selectedMode,
    selectedModelId,
    availableModels,
    recommendedModel,
    isLoading,
    fetchModels,
    fetchRecommendation,
    setMode,
    setModel,
  } = useModelStore();

  const addToast = useToastStore((s) => s.addToast);
  const [dropdownOpen, setDropdownOpen] = useState(false);

  useEffect(() => {
    if (availableModels.length === 0) {
      fetchModels();
    }
  }, [availableModels.length, fetchModels]);

  useEffect(() => {
    if (selectedMode === "auto" && !recommendedModel) {
      fetchRecommendation();
    }
  }, [selectedMode, recommendedModel, fetchRecommendation]);

  const currentModel =
    selectedMode === "auto"
      ? recommendedModel
      : availableModels.find((m) => m.id === selectedModelId) ?? null;

  const handleModeChange = (mode: "auto" | "manual") => {
    const prev = selectedMode;
    setMode(mode);
    if (prev === "manual" && mode === "auto") {
      fetchRecommendation();
    }
    setDropdownOpen(false);
  };

  const handleSelect = (id: string) => {
    setModel(id);
    setDropdownOpen(false);
  };

  if (isLoading && availableModels.length === 0) {
    return (
      <div className="flex items-center justify-end px-4 pb-2">
        <LoadingSkeleton />
      </div>
    );
  }

  return (
    <div className="flex items-center justify-end gap-2 px-4 pb-2">
      {/* Toggle */}
      <div className="relative flex items-center rounded-lg bg-zinc-100 p-0.5 dark:bg-zinc-800">
        <button
          onClick={() => handleModeChange("auto")}
          className={cn(
            "relative z-10 flex items-center gap-1.5 rounded-md px-2.5 py-1 text-[11px] font-medium transition-colors",
            selectedMode === "auto"
              ? "text-zinc-900 dark:text-zinc-100"
              : "text-zinc-500 hover:text-zinc-700 dark:text-zinc-400 dark:hover:text-zinc-300",
          )}
        >
          <Zap className="h-3 w-3" />
          Auto
        </button>
        <button
          onClick={() => handleModeChange("manual")}
          className={cn(
            "relative z-10 flex items-center gap-1.5 rounded-md px-2.5 py-1 text-[11px] font-medium transition-colors",
            selectedMode === "manual"
              ? "text-zinc-900 dark:text-zinc-100"
              : "text-zinc-500 hover:text-zinc-700 dark:text-zinc-400 dark:hover:text-zinc-300",
          )}
        >
          Manual
        </button>
        <motion.div
          layout
          layoutId="mode-pill"
          transition={{ type: "spring", stiffness: 500, damping: 35 }}
          className={cn(
            "absolute inset-y-0.5 rounded-md bg-white shadow-sm dark:bg-zinc-700",
            selectedMode === "auto" ? "left-0.5 right-1/2" : "left-1/2 right-0.5",
          )}
        />
      </div>

      {/* Status area */}
      <div className="relative">
        <AnimatePresence mode="wait">
          {selectedMode === "auto" ? (
            <motion.div
              key="auto"
              initial={{ opacity: 0, x: 6 }}
              animate={{ opacity: 1, x: 0 }}
              exit={{ opacity: 0, x: -6 }}
              transition={{ duration: 0.15 }}
              className="group relative flex items-center gap-2 rounded-lg border border-zinc-200 bg-white px-3 py-1.5 dark:border-zinc-700 dark:bg-zinc-800/50"
            >
              {currentModel && (
                <>
                  <StatusDot status={currentModel.status} />
                  <Zap className="h-3.5 w-3.5 text-purple-500" />
                  <span className="text-xs font-medium text-zinc-700 dark:text-zinc-300">
                    {currentModel.name}
                  </span>
                </>
              )}
              {!currentModel && !isLoading && (
                <span className="text-xs text-zinc-400">No recommendation</span>
              )}
              <div className="invisible absolute -bottom-8 left-1/2 -translate-x-1/2 whitespace-nowrap rounded-md bg-zinc-900 px-2 py-1 text-[10px] text-white opacity-0 transition-all group-hover:visible group-hover:opacity-100 dark:bg-zinc-100 dark:text-zinc-900">
                We&apos;ll pick the best model for your task
              </div>
            </motion.div>
          ) : (
            <motion.div
              key="manual"
              initial={{ opacity: 0, x: 6 }}
              animate={{ opacity: 1, x: 0 }}
              exit={{ opacity: 0, x: -6 }}
              transition={{ duration: 0.15 }}
              className="relative"
            >
              <button
                onClick={() => setDropdownOpen((o) => !o)}
                className="flex items-center gap-2 rounded-lg border border-zinc-200 bg-white px-3 py-1.5 text-xs font-medium text-zinc-700 transition-colors hover:bg-zinc-50 dark:border-zinc-700 dark:bg-zinc-800/50 dark:text-zinc-300 dark:hover:bg-zinc-800"
              >
                {currentModel && <StatusDot status={currentModel.status} />}
                <span>{currentModel?.name ?? "Select model"}</span>
                <ChevronDown
                  className={cn(
                    "h-3.5 w-3.5 text-zinc-400 transition-transform",
                    dropdownOpen && "rotate-180",
                  )}
                />
              </button>

              <AnimatePresence>
                {dropdownOpen && (
                  <SelectDropdown
                    models={availableModels}
                    selectedId={selectedModelId}
                    onSelect={handleSelect}
                    onClose={() => setDropdownOpen(false)}
                  />
                )}
              </AnimatePresence>
            </motion.div>
          )}
        </AnimatePresence>
      </div>
    </div>
  );
}
