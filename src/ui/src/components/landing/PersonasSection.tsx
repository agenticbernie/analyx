const personas = [
  "Researchers",
  "Data Analysts",
  "Students",
  "Product Managers",
  "Founders",
  "Data Scientists",
];

export function PersonasSection() {
  return (
    <section className="border-t border-border-primary px-6 py-24">
      <div className="mx-auto max-w-3xl text-center">
        <h2 className="text-2xl font-semibold tracking-tight sm:text-3xl">
          Built for
        </h2>
        <p className="mt-6 flex flex-wrap justify-center gap-x-8 gap-y-3">
          {personas.map((p) => (
            <span
              key={p}
              className="text-lg text-text-secondary"
            >
              {p}
            </span>
          ))}
        </p>
      </div>
    </section>
  );
}
