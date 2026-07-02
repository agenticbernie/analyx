"use client";

import type { ChangeEvent } from "react";
import { useRef } from "react";
import { FileText, Loader2, Trash2, Upload, Database } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Separator } from "@/components/ui/separator";
import { useStore, type Paper } from "@/store";
import { IntegrityToggle } from "@/components/integrity/IntegrityToggle";
import { usePaperUpload } from "@/hooks/usePaperUpload";

function PaperItem({ paper, onRemove }: { paper: Paper; onRemove: (id: string) => void }) {
  return (
    <div className="group flex items-start gap-3 rounded-lg px-3 py-2 text-sm transition-colors hover:bg-zinc-100 dark:hover:bg-zinc-800">
      <FileText className="mt-0.5 h-4 w-4 shrink-0 text-zinc-400" />
      <div className="min-w-0 flex-1">
        <p className="truncate font-medium text-zinc-900 dark:text-zinc-100">
          {paper.title}
        </p>
        <p className="text-xs text-zinc-500">
          {paper.chunksIndexed} chunks &middot; {paper.uploadedAt}
        </p>
      </div>
      <button
        onClick={() => onRemove(paper.id)}
        className="mt-0.5 hidden shrink-0 text-zinc-400 hover:text-red-500 group-hover:block"
        aria-label={`Remove ${paper.title}`}
      >
        <Trash2 className="h-3.5 w-3.5" />
      </button>
    </div>
  );
}

export function Sidebar() {
  const inputRef = useRef<HTMLInputElement>(null);
  const papers = useStore((s) => s.papers);
  const uploadedDataset = useStore((s) => s.uploadedDataset);
  const removePaper = useStore((s) => s.removePaper);
  const { upload, isUploading, progress } = usePaperUpload();

  const handleFileChange = (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (file) {
      upload(file);
    }
    e.target.value = "";
  };

  return (
    <aside className="flex w-72 flex-col border-r border-zinc-200 bg-zinc-50 dark:border-zinc-800 dark:bg-zinc-900">
      <div className="flex-1 overflow-y-auto p-3 space-y-4">
        <section className="space-y-1">
          <div className="flex items-center justify-between px-3">
            <h2 className="text-sm font-semibold text-zinc-500 uppercase tracking-wider">
              Literature
            </h2>
            <Database className="h-4 w-4 text-zinc-400" />
          </div>
          {papers.length === 0 ? (
            <p className="px-3 py-6 text-center text-sm text-zinc-400">
              No papers yet. Upload a research file to add one.
            </p>
          ) : (
            papers.map((p) => <PaperItem key={p.id} paper={p} onRemove={removePaper} />)
          )}
        </section>

        <section className="space-y-1">
          <div className="flex items-center justify-between px-3">
            <h2 className="text-sm font-semibold text-zinc-500 uppercase tracking-wider">
              Dataset
            </h2>
            <Database className="h-4 w-4 text-zinc-400" />
          </div>
          {uploadedDataset ? (
            <div className="rounded-lg border border-zinc-200 bg-white/70 px-3 py-2 dark:border-zinc-800 dark:bg-zinc-950/40">
              <p className="truncate text-sm font-medium text-zinc-900 dark:text-zinc-100">
                {uploadedDataset.filename}
              </p>
              <p className="mt-0.5 text-xs text-zinc-500 dark:text-zinc-400">
                ready for analysis
              </p>
            </div>
          ) : (
            <p className="px-3 py-6 text-center text-sm text-zinc-400">
              No dataset uploaded yet.
            </p>
          )}
        </section>

        <section className="rounded-xl border border-zinc-200 bg-white/80 p-3 dark:border-zinc-800 dark:bg-zinc-950/40">
          <div className="space-y-1">
            <h2 className="text-sm font-semibold text-zinc-900 dark:text-zinc-100">
              Upload research file
            </h2>
            <p className="text-xs text-zinc-500 dark:text-zinc-400">
              PDF, CSV, XLS, XLSX supported
            </p>
          </div>

          <input
            ref={inputRef}
            type="file"
            accept=".pdf,.csv,.xls,.xlsx,application/pdf"
            onChange={handleFileChange}
            className="hidden"
            aria-hidden="true"
          />

          <Button
            variant="default"
            onClick={() => inputRef.current?.click()}
            disabled={isUploading}
            className="mt-3 w-full rounded-xl"
          >
            {isUploading ? (
              <Loader2 className="mr-2 h-4 w-4 animate-spin" />
            ) : (
              <Upload className="mr-2 h-4 w-4" />
            )}
            Upload research file
          </Button>

          {progress && (
            <div className="mt-3 space-y-1">
              <div className="h-1.5 w-full overflow-hidden rounded-full bg-zinc-200 dark:bg-zinc-700">
                <div
                  className="h-full rounded-full bg-sky-500 transition-all duration-300"
                  style={{ width: `${Math.min(100, progress.percent)}%` }}
                />
              </div>
              <p className="text-[11px] text-zinc-500 dark:text-zinc-400">
                {progress.label}
              </p>
            </div>
          )}
        </section>
      </div>

      <Separator />

      <div className="space-y-2 p-3">
        <IntegrityToggle />

        <Card className="bg-white/50 dark:bg-zinc-800/50">
          <CardHeader className="p-3 pb-1">
            <CardTitle className="text-xs font-medium text-zinc-500">
              Quick Stats
            </CardTitle>
          </CardHeader>
          <CardContent className="space-y-1 p-3 pt-1 text-xs text-zinc-600 dark:text-zinc-400">
            <p>{papers.length} paper(s) indexed</p>
            <p>{papers.reduce((a, p) => a + p.chunksIndexed, 0)} total chunks</p>
            <p>{uploadedDataset ? "1 dataset ready" : "No dataset ready"}</p>
          </CardContent>
        </Card>
      </div>
    </aside>
  );
}
