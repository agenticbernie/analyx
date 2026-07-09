export interface ColumnDef {
  key: string;
  label: string;
  align?: "left" | "right" | "center";
  format?: (value: unknown) => string;
}

export function InlineDataTable({
  columns,
  rows,
  caption,
}: {
  columns: ColumnDef[];
  rows: Record<string, unknown>[];
  caption?: string;
}) {
  return (
    <div className="overflow-x-auto rounded-lg border border-border-primary">
      <table className="min-w-full text-xs">
        <thead>
          <tr className="border-b border-border-primary bg-bg-muted">
            {columns.map((col) => (
              <th
                key={col.key}
                className={`px-4 py-2.5 text-${
                  col.align === "right" ? "right" : col.align === "center" ? "center" : "left"
                } font-medium text-text-tertiary`}
              >
                {col.label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, i) => (
            <tr
              key={i}
              className="border-b border-border-secondary last:border-0 hover:bg-bg-muted/50"
            >
              {columns.map((col) => {
                const raw = row[col.key];
                const display = col.format ? col.format(raw) : String(raw ?? "");
                return (
                  <td
                    key={col.key}
                    className={`px-4 py-2 text-${
                      col.align === "right" ? "right" : col.align === "center" ? "center" : "left"
                    } font-mono text-text-primary`}
                  >
                    {display}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
      {caption && (
        <p className="border-t border-border-secondary px-4 py-2 text-[11px] text-text-tertiary">
          {caption}
        </p>
      )}
    </div>
  );
}