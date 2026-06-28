"use client";

import { FileText, Plus, Trash2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Separator } from "@/components/ui/separator";
import { useStore, type Paper } from "@/store";
import { IntegrityToggle } from "@/components/integrity/IntegrityToggle";

function PaperItem({ paper, onRemove }: { paper: Paper; onRemove: (id: string) => void }) {
  return (
    <div className="group flex items-start gap-3 rounded-lg px-3 py-2 text-sm transition-colors hover:bg-zinc-100 dark:hover:bg-zinc-800">
      <FileText className="mt-0.5 h-4 w-4 shrink-0 text-zinc-400" />
      <div className="flex-1 min-w-0">
        <p className="truncate font-medium text-zinc-900 dark:text-zinc-100">
          {paper.title}
        </p>
        <p className="text-xs text-zinc-500">
          {paper.chunksIndexed} chunks · {paper.uploadedAt}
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
  const papers = useStore((s) => s.papers);
  const addPaper = useStore((s) => s.addPaper);
  const removePaper = useStore((s) => s.removePaper);

  const handleAddPaper = () => {
    const id = crypto.randomUUID();
    addPaper({
      id,
      title: `Paper ${papers.length + 1}`,
      chunksIndexed: 0,
      uploadedAt: new Date().toLocaleDateString(),
    });
  };

  return (
    <aside className="flex w-72 flex-col border-r border-zinc-200 bg-zinc-50 dark:border-zinc-800 dark:bg-zinc-900">
      <div className="flex items-center justify-between p-4 pb-2">
        <h2 className="text-sm font-semibold text-zinc-500 uppercase tracking-wider">
          Literature
        </h2>
        <Button variant="ghost" size="icon" onClick={handleAddPaper} title="Add paper">
          <Plus className="h-4 w-4" />
        </Button>
      </div>

      <Separator />

      <div className="flex-1 overflow-y-auto p-3 space-y-1">
        {papers.length === 0 && (
          <p className="px-3 py-8 text-center text-sm text-zinc-400">
            No papers yet. Click + to add one.
          </p>
        )}
        {papers.map((p) => (
          <PaperItem key={p.id} paper={p} onRemove={removePaper} />
        ))}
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
          <CardContent className="p-3 pt-1 text-xs text-zinc-600 dark:text-zinc-400">
            <p>{papers.length} paper(s) indexed</p>
            <p>
              {papers.reduce((a, p) => a + p.chunksIndexed, 0)} total chunks
            </p>
          </CardContent>
        </Card>
      </div>
    </aside>
  );
}
