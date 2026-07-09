const steps = [
  {
    step: "01",
    title: "Upload",
    description: "Drag and drop a CSV or Excel file. No configuration needed.",
  },
  {
    step: "02",
    title: "Agent analyzes",
    description: "Bernorix reads your data, runs statistical analysis, and identifies key patterns.",
  },
  {
    step: "03",
    title: "Insight appears",
    description: "Results are presented in plain language — means, correlations, significance, and more.",
  },
  {
    step: "04",
    title: "Discuss deeper",
    description: "Ask follow-up questions. Bernorix remembers context and digs deeper into your data.",
  },
];

export function HowItWorks() {
  return (
    <section id="how-it-works" className="border-t border-border-primary px-6 py-24">
      <div className="mx-auto max-w-5xl">
        <h2 className="text-center text-2xl font-semibold tracking-tight sm:text-3xl">
          How it works
        </h2>
        <p className="mt-3 text-center text-text-secondary">
          Four steps from data to insight.
        </p>
        <div className="mt-16 grid gap-8 sm:grid-cols-2 lg:grid-cols-4">
          {steps.map((s, i) => (
            <div key={s.step} className="relative">
              {i < steps.length - 1 && (
                <div className="absolute -right-4 top-6 hidden h-px w-8 bg-border-primary lg:block" />
              )}
              <div className="mb-4 flex h-12 w-12 items-center justify-center rounded-xl bg-accent-subtle text-sm font-semibold text-accent">
                {s.step}
              </div>
              <h3 className="mb-2 text-base font-semibold">{s.title}</h3>
              <p className="text-sm leading-relaxed text-text-secondary">
                {s.description}
              </p>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}
