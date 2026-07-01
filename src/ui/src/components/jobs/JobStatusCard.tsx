"use client";

import { Clock3, Loader2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import type { Job, JobEvent } from "@/hooks/useApi";
import { isTerminalJobStatus } from "@/hooks/useApi";

export function JobStatusCard({
  job,
  latestEvent,
  onViewResult,
}: {
  job: Job;
  latestEvent?: JobEvent;
  onViewResult?: () => void;
}) {
  const isTerminal = isTerminalJobStatus(job.status);

  return (
    <Card className="border-zinc-200 bg-white dark:border-zinc-800 dark:bg-zinc-900">
      <CardContent className="space-y-3 p-3">
        <div className="flex items-start justify-between gap-3">
          <div className="space-y-1">
            <p className="text-sm font-medium text-zinc-900 dark:text-zinc-100">
              Background analysis
            </p>
            <p className="text-xs text-zinc-500 dark:text-zinc-400">
              {job.status.replaceAll("_", " ")} • {job.progress_percent}%
              {job.estimated_time_range ? ` • ${job.estimated_time_range}` : ""}
            </p>
          </div>
          {!isTerminal ? (
            <Loader2 className="mt-0.5 h-4 w-4 animate-spin text-zinc-500" />
          ) : (
            <Clock3 className="mt-0.5 h-4 w-4 text-zinc-500" />
          )}
        </div>

        <div className="h-1.5 w-full overflow-hidden rounded-full bg-zinc-200 dark:bg-zinc-800">
          <div
            className="h-full rounded-full bg-zinc-900 transition-all dark:bg-zinc-100"
            style={{ width: `${Math.min(100, Math.max(0, job.progress_percent))}%` }}
          />
        </div>

        <p className="text-xs text-zinc-600 dark:text-zinc-300">
          {latestEvent?.message || "Waiting for the worker to pick up the job."}
        </p>

        <div className="flex justify-end">
          <Button
            size="sm"
            variant="outline"
            disabled={!isTerminal}
            onClick={onViewResult}
            className="h-8"
          >
            View result
          </Button>
        </div>
      </CardContent>
    </Card>
  );
}
