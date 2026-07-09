"use client";

import { Play, LayoutGrid, ArrowLeft } from "lucide-react";
import Link from "next/link";
import { Button } from "@/components/ui/button";
import { useStore } from "@/store";

export function ModelToolbar({
  onAnalyze,
  onReLayout,
  isAnalyzing,
  canAnalyze,
}: {
  onAnalyze: () => void;
  onReLayout: () => void;
  onExport: () => void;
  isAnalyzing: boolean;
  canAnalyze: boolean;
}) {
  const uploadedDataset = useStore((s) => s.uploadedDataset);
  const nodes = useStore((s) => s.pathDiagram.nodes);
  const edges = useStore((s) => s.pathDiagram.edges);

  let disableReason = "";
  const hasDepVar = nodes.some((n) => n.type === "DEPENDENT");

  if (nodes.length === 0) disableReason = "Add at least one variable";
  else if (edges.length === 0) disableReason = "Connect variables with hypotheses";
  else if (!hasDepVar) disableReason = "Add a dependent (outcome) variable";
  else if (!uploadedDataset) disableReason = "Upload a dataset to run analysis";

  return (
    <div className="flex items-center justify-between border-b border-border-primary bg-bg-primary px-4 py-2.5">
      <div className="flex items-center gap-3">
        <Button asChild variant="ghost" size="sm">
          <Link href="/app">
            <ArrowLeft className="h-4 w-4" />
          </Link>
        </Button>
        <div className="h-4 w-px bg-border-primary" />
        <h1 className="text-sm font-semibold">Model Builder</h1>
        {uploadedDataset && (
          <span className="text-xs text-text-tertiary">
            / {uploadedDataset.filename}
          </span>
        )}
      </div>

      <div className="flex items-center gap-2">
        <Button
          variant="ghost"
          size="sm"
          onClick={onReLayout}
          title="Auto-layout diagram"
        >
          <LayoutGrid className="h-4 w-4" />
        </Button>
        <Button
          size="sm"
          onClick={onAnalyze}
          disabled={!canAnalyze || isAnalyzing}
          title={disableReason || "Run SEM analysis"}
        >
          <Play className="mr-1 h-4 w-4" />
          {isAnalyzing ? "Running..." : "Run SEM"}
        </Button>
      </div>
    </div>
  );
}