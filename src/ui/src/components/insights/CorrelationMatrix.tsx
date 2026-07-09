export interface CorrelationEntry {
  var1: string;
  var2: string;
  r: number;
  p: number;
}

function significanceLevel(p: number): "high" | "moderate" | "none" {
  if (p < 0.01) return "high";
  if (p < 0.05) return "moderate";
  return "none";
}

const sigColors: Record<string, string> = {
  high: "text-success",
  moderate: "text-warning",
  none: "text-text-tertiary",
};

export function CorrelationMatrix({
  correlations,
}: {
  correlations: CorrelationEntry[];
}) {
  if (correlations.length === 0) return null;

  const ordered = [...correlations].sort((a, b) => Math.abs(b.r) - Math.abs(a.r));

  return (
    <div className="rounded-xl border border-border-primary">
      <div className="border-b border-border-primary px-4 py-2.5 text-xs font-medium text-text-tertiary uppercase tracking-wider">
        Correlations
      </div>
      <div className="divide-y divide-border-secondary">
        {ordered.map((c) => {
          const sig = significanceLevel(c.p);
          const stars = sig === "high" ? "**" : sig === "moderate" ? "*" : "";
          return (
            <div
              key={`${c.var1}-${c.var2}`}
              className="flex items-center justify-between px-4 py-2.5 text-sm"
            >
              <span className="truncate text-text-primary">
                {c.var1} ↔ {c.var2}
              </span>
              <div className="flex items-center gap-4 shrink-0 ml-4">
                <span className="font-mono text-sm font-medium tabular-nums">
                  r = {c.r.toFixed(3)}
                </span>
                <span className={`font-mono text-xs tabular-nums ${sigColors[sig]}`}>
                  p {c.p < 0.001 ? "< 0.001" : `= ${c.p.toFixed(3)}`}
                  {stars}
                </span>
              </div>
            </div>
          );
        })}
      </div>
      <div className="border-t border-border-secondary px-4 py-2 text-[11px] text-text-tertiary">
        * p &lt; 0.05 &nbsp; ** p &lt; 0.01
      </div>
    </div>
  );
}