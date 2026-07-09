import { Download, BarChart3 } from "lucide-react";
import { Button } from "@/components/ui/button";

type Section = {
  type: "text" | "stat" | "correlation" | "table" | "error";
  label?: string;
  body: string;
  value?: string;
};

export interface InsightData {
  title: string;
  sections: Section[];
  actions?: { label: string; onClick?: () => void }[];
}

export function InsightBlock({ insight }: { insight: InsightData }) {
  return (
    <div className="rounded-2xl border border-border-primary p-5 text-sm">
      <div className="mb-4 flex items-center gap-2">
        <BarChart3 className="h-4 w-4 text-accent" />
        <span className="font-medium">{insight.title}</span>
      </div>

      <div className="space-y-3">
        {insight.sections.map((section, i) => {
          switch (section.type) {
            case "stat":
              return (
                <div key={i} className="flex items-center justify-between border-b border-border-secondary pb-2 last:border-0 last:pb-0">
                  <span className="text-text-secondary">{section.body}</span>
                  {section.value && (
                    <span className="ml-4 font-mono text-sm font-medium">
                      {section.value}
                    </span>
                  )}
                </div>
              );
            case "correlation":
              return (
                <div key={i} className="rounded-lg bg-accent-subtle p-3 text-xs leading-relaxed">
                  <p className="font-medium text-accent">{section.label}</p>
                  <p className="mt-1 text-text-secondary">{section.body}</p>
                </div>
              );
            case "error":
              return (
                <div key={i} className="rounded-lg bg-red-50 p-3 text-xs text-error dark:bg-red-950/30">
                  {section.body}
                </div>
              );
            case "table":
              return (
                <div key={i} className="overflow-x-auto rounded-lg border border-border-primary">
                  <div className="whitespace-pre-wrap bg-bg-muted p-3 font-mono text-xs leading-relaxed text-text-secondary">
                    {section.body}
                  </div>
                </div>
              );
            default:
              return (
                <p key={i} className="text-text-secondary leading-relaxed">
                  {section.body}
                </p>
              );
          }
        })}
      </div>

      {insight.actions && insight.actions.length > 0 && (
        <div className="mt-4 flex items-center gap-2">
          {insight.actions.map((action, i) => (
            <Button key={i} variant="outline" size="sm" onClick={action.onClick}>
              {action.label === "Export" && <Download className="mr-1 h-3.5 w-3.5" />}
              {action.label}
            </Button>
          ))}
        </div>
      )}
    </div>
  );
}