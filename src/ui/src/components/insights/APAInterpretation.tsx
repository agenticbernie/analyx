import type { AnalysisResult } from "@/store";
import { CheckCircle2, AlertTriangle, Info } from "lucide-react";

interface FitGuide {
  label: string;
  value: number;
  threshold: string;
  status: "good" | "acceptable" | "poor";
}

function evaluateFit(result: AnalysisResult): FitGuide[] {
  const guides: FitGuide[] = [];
  const fi = result.fit_indices;

  if (fi.cfi !== undefined) {
    guides.push({
      label: "CFI",
      value: fi.cfi,
      threshold: "≥ 0.95 good, ≥ 0.90 acceptable",
      status: fi.cfi >= 0.95 ? "good" : fi.cfi >= 0.90 ? "acceptable" : "poor",
    });
  }
  if (fi.rmsea !== undefined) {
    guides.push({
      label: "RMSEA",
      value: fi.rmsea,
      threshold: "≤ 0.05 good, ≤ 0.08 acceptable",
      status: fi.rmsea <= 0.05 ? "good" : fi.rmsea <= 0.08 ? "acceptable" : "poor",
    });
  }
  if (fi.srmr !== undefined) {
    guides.push({
      label: "SRMR",
      value: fi.srmr,
      threshold: "≤ 0.05 good, ≤ 0.08 acceptable",
      status: fi.srmr <= 0.05 ? "good" : fi.srmr <= 0.08 ? "acceptable" : "poor",
    });
  }

  return guides;
}

const statusIcon: Record<string, typeof CheckCircle2> = {
  good: CheckCircle2,
  acceptable: AlertTriangle,
  poor: AlertTriangle,
};

const statusColor: Record<string, string> = {
  good: "text-success",
  acceptable: "text-warning",
  poor: "text-error",
};

export function APAInterpretation({ result }: { result: AnalysisResult }) {
  if (result.status === "error" || !result.fit_indices || Object.keys(result.fit_indices).length === 0) {
    return null;
  }

  const fitGuides = evaluateFit(result);
  const hasSig = Object.values(result.p_values).some((p) => p < 0.05);

  return (
    <div className="rounded-xl border border-border-primary">
      <div className="flex items-center gap-2 border-b border-border-primary px-4 py-2.5">
        <Info className="h-4 w-4 text-accent" />
        <span className="text-xs font-medium uppercase tracking-wider text-text-tertiary">
          Model Fit Interpretation
        </span>
      </div>

      <div className="divide-y divide-border-secondary">
        {fitGuides.map((f) => {
          const StatusIcon = statusIcon[f.status];
          return (
            <div
              key={f.label}
              className="flex items-center justify-between px-4 py-2.5 text-sm"
            >
              <div className="flex items-center gap-3">
                <StatusIcon className={`h-4 w-4 ${statusColor[f.status]}`} />
                <span className="font-medium text-text-primary">{f.label}</span>
              </div>
              <div className="text-right">
                <span className="font-mono text-sm tabular-nums">{f.value.toFixed(3)}</span>
                <p className="text-[11px] text-text-tertiary">{f.threshold}</p>
              </div>
            </div>
          );
        })}
      </div>

      <div className="border-t border-border-secondary px-4 py-3 text-sm leading-relaxed text-text-secondary">
        {fitGuides.every((f) => f.status === "good") ? (
          <p>
            The model shows <strong className="text-text-primary">excellent fit</strong> across all indices.
            This suggests the hypothesized relationships are consistent with the observed data.
          </p>
        ) : fitGuides.some((f) => f.status === "poor") ? (
          <p>
            The model fit is <strong className="text-text-primary">below recommended thresholds</strong>{" "}
            on some indices. Consider revising the model specification or checking for
            misspecified paths.
          </p>
        ) : (
          <p>
            The model shows <strong className="text-text-primary">acceptable fit</strong>.
            Results should be interpreted with consideration of the overall evidence.
          </p>
        )}
        {hasSig && (
          <p className="mt-2">
            Significant path coefficients detected (p &lt; 0.05).
          </p>
        )}
      </div>
    </div>
  );
}