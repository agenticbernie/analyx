"use client";

import { useState, useCallback } from "react";
import { Send } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useStore } from "@/store";

export function ChatInput({
  onRunAnalysis,
}: {
  onRunAnalysis?: (method: "descriptive" | "pls_sem" | "cb_sem", syntax?: string) => void;
}) {
  const [input, setInput] = useState("");
  const uploadedDataset = useStore((s) => s.uploadedDataset);
  const addChatMessage = useStore((s) => s.addChatMessage);

  const handleSend = useCallback(() => {
    const text = input.trim();
    if (!text) return;
    setInput("");

    addChatMessage({
      id: crypto.randomUUID(),
      role: "user",
      text,
      timestamp: Date.now(),
    });

    if (onRunAnalysis && text.toLowerCase().includes("run")) {
      onRunAnalysis("descriptive");
      return;
    }
    setTimeout(() => {
      addChatMessage({
        id: crypto.randomUUID(),
        role: "assistant",
        text: "Thanks for the question! I'll dive deeper into this. Analyses and SEM models can be triggered from here.",
        timestamp: Date.now(),
      });
    }, 800);
  }, [input, addChatMessage, onRunAnalysis]);

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
  };

  return (
    <div className="mx-auto flex w-full max-w-3xl gap-2">
      <input
        value={input}
        onChange={(e) => setInput(e.target.value)}
        onKeyDown={handleKeyDown}
        placeholder={
          uploadedDataset
            ? "Ask a question about your data..."
            : "Upload a dataset to get started"
        }
        disabled={!uploadedDataset}
        className="flex-1 rounded-xl border border-border-primary bg-bg-muted px-5 py-3 text-sm outline-none transition-colors focus:border-accent focus:bg-bg-primary disabled:opacity-40"
      />
      <Button
        size="icon"
        onClick={handleSend}
        disabled={!input.trim() || !uploadedDataset}
        className="shrink-0 rounded-xl"
      >
        <Send className="h-4 w-4" />
      </Button>
    </div>
  );
}
