const features = [
  "Descriptive statistics — mean, median, standard deviation, range",
  "Correlation analysis — find relationships between variables",
  "SEM / Path analysis — test complex causal models",
  "Export — SPSS, Stata, AMOS syntax and APA-formatted reports",
  "Conversation — ask follow-up questions and drill deeper",
  "RAG — upload research papers for context-aware analysis",
];

export function FeaturesSection() {
  return (
    <section className="border-t border-border-primary px-6 py-24">
      <div className="mx-auto max-w-3xl">
        <h2 className="text-center text-2xl font-semibold tracking-tight sm:text-3xl">
          What you can do
        </h2>
        <p className="mt-3 text-center text-text-secondary">
          Real statistical power, zero friction.
        </p>
        <ul className="mt-12 space-y-4">
          {features.map((f) => (
            <li key={f} className="flex items-start gap-3 text-base">
              <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-accent" />
              <span className="text-text-secondary">{f}</span>
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}
