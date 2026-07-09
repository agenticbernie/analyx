import Link from "next/link";
import { Button } from "@/components/ui/button";

export function HeroSection() {
  return (
    <section className="flex min-h-[85vh] flex-col items-center justify-center px-6 pt-24">
      <div className="mx-auto max-w-3xl text-center">
        <div className="mb-8 inline-flex items-center gap-1.5 rounded-full border border-border-primary bg-bg-muted px-4 py-1.5 text-sm text-text-secondary">
          AI Data Analysis Agent
        </div>
        <h1 className="text-4xl font-bold leading-tight tracking-tight sm:text-5xl lg:text-6xl">
          Upload a dataset.
          <br />
          Get insights instantly.
        </h1>
        <p className="mx-auto mt-6 max-w-xl text-lg leading-relaxed text-text-secondary">
          Bernorix is an AI analyst for your data. Upload a CSV, and get a
          plain-English analysis. No dashboards. No setup. No code.
        </p>
        <div className="mt-10 flex items-center justify-center gap-4">
          <Button asChild size="lg" className="rounded-full px-8">
            <Link href="/app">Upload your dataset</Link>
          </Button>
          <Button asChild variant="outline" size="lg" className="rounded-full px-8">
            <a href="#how-it-works">See how it works</a>
          </Button>
        </div>
      </div>
    </section>
  );
}
