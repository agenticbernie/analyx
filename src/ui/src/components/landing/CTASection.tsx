import Link from "next/link";
import { Button } from "@/components/ui/button";

export function CTASection() {
  return (
    <section className="border-t border-border-primary px-6 py-24">
      <div className="mx-auto max-w-2xl text-center">
        <h2 className="text-2xl font-semibold tracking-tight sm:text-3xl">
          Ready to analyze your data?
        </h2>
        <p className="mt-4 text-lg text-text-secondary">
          No sign-up required. Upload a dataset and get insights in seconds.
        </p>
        <Button asChild size="lg" className="mt-10 rounded-full px-10">
          <Link href="/app">Get Started — it&apos;s free</Link>
        </Button>
      </div>
    </section>
  );
}
