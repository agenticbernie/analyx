export function Footer() {
  return (
    <footer className="border-t border-border-primary">
      <div className="mx-auto flex max-w-6xl items-center justify-between px-6 py-8">
        <div className="flex items-center gap-2 text-sm text-text-secondary">
          <span className="flex h-6 w-6 items-center justify-center rounded-md bg-accent/10 text-xs font-semibold text-accent">
            B
          </span>
          Bernorix
        </div>
        <p className="text-sm text-text-tertiary">
          MarineVC portfolio company
        </p>
      </div>
    </footer>
  );
}
