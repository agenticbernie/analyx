const comparisons = [
  {
    vs: "ChatGPT",
    line: "ChatGPT can't run statistics on your CSV. Bernorix can.",
  },
  {
    vs: "PowerBI",
    line: "No dashboard setup. No drag-and-drop charts. Just ask.",
  },
  {
    vs: "Excel",
    line: "No formulas. No pivot tables. Just upload and ask.",
  },
  {
    vs: "Notebook",
    line: "No Python, no Jupyter, no code at all. Just English.",
  },
];

export function ComparisonGrid() {
  return (
    <section className="border-t border-border-primary px-6 py-24">
      <div className="mx-auto max-w-5xl">
        <h2 className="text-center text-2xl font-semibold tracking-tight sm:text-3xl">
          Why Bernorix
        </h2>
        <p className="mt-3 text-center text-text-secondary">
          Different by design. Not another dashboard.
        </p>
        <div className="mt-16 grid gap-6 sm:grid-cols-2">
          {comparisons.map((c) => (
            <div
              key={c.vs}
              className="rounded-xl border border-border-primary bg-bg-muted p-6"
            >
              <p className="mb-1 text-xs font-medium uppercase tracking-wider text-text-tertiary">
                vs {c.vs}
              </p>
              <p className="text-base leading-relaxed text-text-primary">
                {c.line}
              </p>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}
