import { useDatasetPreview } from "@/hooks/useApi";
import { useStore } from "@/store";

function inferColumnType(col: { name: string; inferred_type: string }): string {
  const t = col.inferred_type.toLowerCase();
  if (t.includes("int") || t.includes("float") || t.includes("number") || t.includes("numeric"))
    return "numeric";
  if (t.includes("date") || t.includes("time") || t.includes("datetime"))
    return "date";
  if (t.includes("bool"))
    return "boolean";
  if (t.includes("cat") || t.includes("str") || t.includes("text") || t.includes("object"))
    return "categorical";
  return "other";
}

const typeColors: Record<string, string> = {
  numeric: "bg-info/10 text-info",
  categorical: "bg-success/10 text-success",
  date: "bg-warning/10 text-warning",
  boolean: "bg-accent/10 text-accent",
  other: "bg-muted text-text-tertiary",
};

export function DatasetSummaryCard() {
  const uploadedDataset = useStore((s) => s.uploadedDataset);
  const { data, isLoading } = useDatasetPreview(uploadedDataset?.dataset_id);

  if (!uploadedDataset || isLoading || !data) return null;

  const typeCounts: Record<string, number> = {};
  for (const col of data.columns) {
    const type = inferColumnType(col);
    typeCounts[type] = (typeCounts[type] || 0) + 1;
  }

  return (
    <div className="rounded-2xl border border-border-primary bg-bg-muted p-5 text-sm">
      <div className="mb-4 flex items-center gap-2 text-text-secondary">
        <span className="font-medium text-text-primary">
          {uploadedDataset.filename}
        </span>
        <span className="text-text-tertiary">&middot;</span>
        <span>{data.column_count} columns</span>
        <span className="text-text-tertiary">&middot;</span>
        <span>{data.preview_row_count}+ rows</span>
      </div>

      <div className="mb-4 flex flex-wrap gap-2">
        {Object.entries(typeCounts).map(([type, count]) => (
          <span
            key={type}
            className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${
              typeColors[type] || typeColors.other
            }`}
          >
            {count} {type}
          </span>
        ))}
      </div>

      <Divider />

      <div className="overflow-x-auto">
        <table className="w-full text-xs">
          <thead>
            <tr className="border-b border-border-primary">
              <th className="pb-1.5 pr-3 text-left font-medium text-text-tertiary">#</th>
              {data.columns.map((col) => (
                <th
                  key={col.name}
                  className="pb-1.5 pr-3 text-left font-medium text-text-tertiary"
                >
                  {col.name}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {data.preview_rows.slice(0, 3).map((row, i) => (
              <tr key={i} className="border-b border-border-secondary last:border-0">
                <td className="py-1.5 pr-3 text-text-tertiary">{i + 1}</td>
                {data.columns.map((col) => (
                  <td
                    key={col.name}
                    className="max-w-[160px] truncate py-1.5 pr-3 text-text-primary"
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

      <p className="mt-3 text-xs text-text-tertiary">
        Showing first {data.preview_rows.length} of {data.preview_row_count}+ rows
      </p>
    </div>
  );
}

function Divider({ className }: { className?: string }) {
  return <div className={`mb-4 h-px bg-border-primary ${className ?? ""}`} />;
}