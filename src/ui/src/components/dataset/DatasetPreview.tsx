"use client";

import { useCallback } from "react";
import { Table2, Loader2, AlertCircle, Play } from "lucide-react";
import { useDatasetPreview, type DatasetPreview as DatasetPreviewType, useCreateAnalyzeJob } from "@/hooks/useApi";
import { useStore } from "@/store";
import { Button } from "@/components/ui/button";
import { saveActiveJob } from "@/lib/jobs";
import { useToastStore } from "@/store/toastStore";

export function DatasetPreview() {
  const uploadedDataset = useStore((s) => s.uploadedDataset);
  const datasetId = uploadedDataset?.dataset_id;
  const { data, isLoading, error } = useDatasetPreview(datasetId);
  const csvFile = useStore((s) => s.csvFile);
  const setUIState = useStore((s) => s.setUIState);
  const analyzeMutation = useCreateAnalyzeJob();
  const addToast = useToastStore((s) => s.addToast);

  const handleQuickAnalyze = useCallback(() => {
    if (!csvFile || !uploadedDataset) {
      addToast({ message: "No dataset loaded.", type: "info" });
      return;
    }

    analyzeMutation.mutate(
      {
        method: "descriptive",
        model_syntax: "",
        data_file_path: csvFile,
        options: {
          dataset_id: uploadedDataset.dataset_id,
          storage_backend: uploadedDataset.storage_backend,
        },
      },
      {
        onSuccess: (job) => {
          saveActiveJob({
            job_id: job.job_id,
            job_type: "analyze",
            status: job.status,
            mode: job.mode,
            estimated_time_range: job.estimated_time_range,
            local_created_at: Date.now(),
          });
          setUIState({ activeView: "results" });
          addToast({
            message: `Quick analysis started. Estimated time: ${job.estimated_time_range ?? "about a minute"}.`,
            type: "success",
          });
        },
      }
    );
  }, [analyzeMutation, addToast, csvFile, setUIState, uploadedDataset]);

  if (!uploadedDataset) {
    return (
      <div className="flex flex-1 items-center justify-center">
        <div className="flex flex-col items-center gap-3 rounded-xl border border-dashed border-zinc-300 bg-white/60 px-8 py-10 text-center dark:border-zinc-600 dark:bg-zinc-900/60">
          <Table2 className="h-8 w-8 text-zinc-300" />
          <div>
            <p className="text-sm font-medium text-zinc-500 dark:text-zinc-400">
              No dataset loaded
            </p>
            <p className="mt-1 text-xs text-zinc-400 dark:text-zinc-500">
              Upload a CSV, XLS, or XLSX file using the sidebar to preview your data.
            </p>
          </div>
        </div>
      </div>
    );
  }

  if (isLoading) {
    return (
      <div className="flex flex-1 items-center justify-center">
        <div className="flex items-center gap-2 text-sm text-zinc-500">
          <Loader2 className="h-4 w-4 animate-spin" />
          Loading preview...
        </div>
      </div>
    );
  }

  if (error || !data) {
    return (
      <div className="flex flex-1 items-center justify-center">
        <div className="flex items-center gap-2 text-sm text-red-500">
          <AlertCircle className="h-4 w-4" />
          Failed to load dataset preview.
        </div>
      </div>
    );
  }

  return (
    <div className="flex flex-1 flex-col">
      <div className="flex items-center justify-between border-b border-zinc-200 bg-white px-4 py-2 dark:border-zinc-800 dark:bg-zinc-950">
        <h1 className="text-sm font-semibold text-zinc-500 uppercase tracking-wider">
          Data Preview
        </h1>
        <div className="flex items-center gap-3">
          <span className="text-xs text-zinc-400">
            {data.column_count} columns &middot; {data.preview_row_count} rows (preview)
          </span>
          <Button
            size="sm"
            variant="default"
            onClick={handleQuickAnalyze}
            disabled={analyzeMutation.isPending}
            className="rounded-xl"
          >
            {analyzeMutation.isPending ? (
              <Loader2 className="mr-1 h-3.5 w-3.5 animate-spin" />
            ) : (
              <Play className="mr-1 h-3.5 w-3.5" />
            )}
            Run Quick Analysis
          </Button>
        </div>
      </div>

      <DatasetPreviewTable data={data} />
    </div>
  );
}

function DatasetPreviewTable({ data }: { data: DatasetPreviewType }) {
  return (
    <div className="flex-1 overflow-auto p-4">
      <div className="overflow-x-auto rounded-lg border border-zinc-200 dark:border-zinc-700">
        <table className="min-w-full divide-y divide-zinc-200 text-xs dark:divide-zinc-700">
          <thead className="bg-zinc-50 dark:bg-zinc-800">
            <tr>
              <th className="px-3 py-2 text-left font-medium text-zinc-500">#</th>
              {data.columns.map((col) => (
                <th
                  key={col.name}
                  className="px-3 py-2 text-left font-medium text-zinc-500"
                >
                  <div className="flex flex-col gap-0.5">
                    <span>{col.name}</span>
                    <span className="text-[10px] font-normal text-zinc-400">
                      {col.inferred_type}
                    </span>
                  </div>
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-zinc-100 bg-white dark:divide-zinc-800 dark:bg-zinc-950">
            {data.preview_rows.map((row, i) => (
              <tr key={i} className="hover:bg-zinc-50 dark:hover:bg-zinc-900">
                <td className="px-3 py-1.5 text-zinc-400">{i + 1}</td>
                {data.columns.map((col) => (
                  <td
                    key={col.name}
                    className="max-w-[200px] truncate px-3 py-1.5 text-zinc-700 dark:text-zinc-300"
                    title={String(row[col.name] ?? "")}
                  >
                    {String(row[col.name] ?? "")}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
