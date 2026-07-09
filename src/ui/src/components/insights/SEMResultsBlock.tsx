import { Download, GitBranch } from "lucide-react";
import { Button } from "@/components/ui/button";
import { InlineDataTable, type ColumnDef } from "./InlineDataTable";
import { APAInterpretation } from "./APAInterpretation";
import { CorrelationMatrix, type CorrelationEntry } from "./CorrelationMatrix";
import type { AnalysisResult } from "@/store";

export function SEMResultsBlock({
  result,
  onExport,
  onOpenModel,
}: {
  result: AnalysisResult;
  onExport?: () => void;
  onOpenModel?: () => void;
}) {
  if (!result) return null;

  const pathColumns: ColumnDef[] = [
    { key: "path", label: "Path" },
    { key: "coefficient", label: "Coefficient", align: "right", format: (v) => (typeof v === "number" ? v.toFixed(4) : String(v)) },
    { key: "p", label: "p-value", align: "right", format: (v) => (typeof v === "number" ? (v < 0.001 ? "< 0.001" : v.toFixed(4)) : String(v)) },
    { key: "sig", label: "", align: "center", format: (v) => (v ? "***" : "") },
  ];

  const pathRows = Object.entries(result.coefficients)
    .filter(([k]) => !k.endsWith("_mean") && !k.endsWith("_std") && !k.endsWith("_variance") && !k.endsWith("_skewness") && !k.endsWith("_kurtosis") && !k.endsWith("_min") && !k.endsWith("_max") && !k.endsWith("_n"))
    .map(([key, val]) => {
      const pKey = Object.keys(result.p_values).find((pk) => pk.startsWith(key) || key.startsWith(pk.replace(/_p$/, "")));
      const pVal = pKey ? result.p_values[pKey] : 1;
      return {
        path: key.replace(/_/g, " ").replace(/\b\w/g, (l) => l.toUpperCase()),
        coefficient: val,
        p: pVal,
        sig: pVal < 0.05,
      };
    });

  const correlationEntries: CorrelationEntry[] = Object.entries(result.p_values)
    .filter(([k]) => k.includes("_vs_"))
    .map(([k, p]) => {
      const [v1, v2] = k.replace(/_p$/, "").split("_vs_");
      const rKey = Object.keys(result.coefficients).find(
        (ck) => ck.includes(v1) && ck.includes(v2)
      );
      return {
        var1: v1 || "",
        var2: v2 || "",
        r: rKey ? result.coefficients[rKey] : 0,
        p,
      };
    });

  const hasPathResults = pathRows.length > 0;
  const hasCorrelations = correlationEntries.length > 0;

  return (
    <div className="space-y-4">
      {/* Status banner */}
      <div
        className={`flex items-center gap-2 rounded-xl px-4 py-3 text-sm ${
          result.status === "success"
            ? "bg-success/10 text-success"
            : "bg-error/10 text-error"
        }`}
      >
        <span className="font-medium capitalize">{result.status}</span>
        <span className="text-text-tertiary">&middot;</span>
        <span className="font-mono text-xs">
          {(result.execution_time_ms / 1000).toFixed(1)}s
        </span>
      </div>

      {/* Error */}
      {result.error_message && (
        <div className="rounded-xl bg-error/10 px-4 py-3 text-sm text-error">
          {result.error_message}
        </div>
      )}

      {/* Coefficients table */}
      {hasPathResults && (
        <div>
          <div className="mb-2 text-xs font-medium uppercase tracking-wider text-text-tertiary">
            Path Coefficients
          </div>
          <InlineDataTable columns={pathColumns} rows={pathRows} />
        </div>
      )}

      {/* Correlation matrix */}
      {hasCorrelations && (
        <div>
          <CorrelationMatrix correlations={correlationEntries} />
        </div>
      )}

      {/* Fit interpretation */}
      {hasPathResults && <APAInterpretation result={result} />}

      {/* Fit indices summary */}
      {Object.keys(result.fit_indices).length > 0 && (
        <div className="rounded-xl border border-border-primary">
          <div className="border-b border-border-secondary px-4 py-2 text-xs font-medium uppercase tracking-wider text-text-tertiary">
            Fit Indices
          </div>
          <div className="divide-y divide-border-secondary">
            {Object.entries(result.fit_indices).map(([k, v]) => (
              <div
                key={k}
                className="flex items-center justify-between px-4 py-2 text-sm"
              >
                <span className="text-text-secondary">{k.replace(/_/g, " ")}</span>
                <span className="font-mono tabular-nums">
                  {typeof v === "number" ? v.toFixed(3) : v}
                </span>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Actions */}
      <div className="flex items-center gap-2 pt-1">
        {onExport && (
          <Button variant="outline" size="sm" onClick={onExport}>
            <Download className="mr-1 h-3.5 w-3.5" />
            Export
          </Button>
        )}
        {onOpenModel && (
          <Button variant="outline" size="sm" onClick={onOpenModel}>
            <GitBranch className="mr-1 h-3.5 w-3.5" />
            Open Model Builder
          </Button>
        )}
      </div>
    </div>
  );
}