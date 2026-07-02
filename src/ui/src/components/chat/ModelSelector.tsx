"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { ChevronDown, Loader2, Sparkles } from "lucide-react";
import { useModelStore } from "@/store/modelStore";
import { cn } from "@/lib/utils";

export function ModelSelector() {
  const ref = useRef<HTMLDivElement>(null);
  const [open, setOpen] = useState(false);
  const {
    selectedModelOption,
    modelOptions,
    isLoading,
    fetchModelOptions,
    setSelectedModelOption,
  } = useModelStore();

  useEffect(() => {
    if (modelOptions.length === 0) {
      fetchModelOptions();
    }
  }, [fetchModelOptions, modelOptions.length]);

  useEffect(() => {
    const handleClick = (event: MouseEvent) => {
      if (ref.current && !ref.current.contains(event.target as Node)) {
        setOpen(false);
      }
    };
    document.addEventListener("mousedown", handleClick);
    return () => document.removeEventListener("mousedown", handleClick);
  }, []);

  const currentOption = useMemo(
    () => modelOptions.find((item) => item.value === selectedModelOption) ?? modelOptions.find((item) => item.is_default) ?? modelOptions[0] ?? null,
    [modelOptions, selectedModelOption]
  );

  return (
    <div ref={ref} className="relative flex items-center justify-end px-4 pb-2">
      <button
        type="button"
        onClick={() => setOpen((value) => !value)}
        className="flex min-w-0 items-center gap-2 rounded-lg border border-zinc-200 bg-white px-3 py-2 text-left text-xs text-zinc-700 transition-colors hover:bg-zinc-50 dark:border-zinc-700 dark:bg-zinc-800/60 dark:text-zinc-200 dark:hover:bg-zinc-800"
      >
        <Sparkles className="h-3.5 w-3.5 shrink-0 text-zinc-500" />
        {isLoading && modelOptions.length === 0 ? (
          <span className="flex items-center gap-2 text-zinc-400">
            <Loader2 className="h-3.5 w-3.5 animate-spin" />
            Loading models
          </span>
        ) : (
          <span className="truncate">
            {currentOption?.label ?? "OpenAI — Recommended"}
          </span>
        )}
        <ChevronDown className={cn("h-3.5 w-3.5 shrink-0 text-zinc-400 transition-transform", open && "rotate-180")} />
      </button>

      {open && (
        <div className="absolute right-4 top-full z-50 mt-2 w-[18rem] overflow-hidden rounded-xl border border-zinc-200 bg-white shadow-lg dark:border-zinc-700 dark:bg-zinc-900">
          {modelOptions.map((option) => (
            <button
              key={option.value}
              type="button"
              onClick={() => {
                setSelectedModelOption(option.value);
                setOpen(false);
              }}
              className={cn(
                "flex w-full items-start gap-3 border-b border-zinc-100 px-3 py-3 text-left last:border-b-0 hover:bg-zinc-50 dark:border-zinc-800 dark:hover:bg-zinc-800/60",
                selectedModelOption === option.value && "bg-zinc-50 dark:bg-zinc-800/60"
              )}
            >
              <span
                className={cn(
                  "mt-1 h-2 w-2 shrink-0 rounded-full",
                  option.is_default ? "bg-emerald-500" : "bg-sky-500"
                )}
              />
              <span className="min-w-0">
                <span className="block text-sm font-medium text-zinc-900 dark:text-zinc-100">
                  {option.label}
                </span>
                <span className="mt-0.5 block text-[11px] text-zinc-500 dark:text-zinc-400">
                  {option.recommended_for.join(" · ")}
                </span>
              </span>
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
