import { Navbar } from "@/components/landing/Navbar";
import { HeroSection } from "@/components/landing/HeroSection";
import { HowItWorks } from "@/components/landing/HowItWorks";
import { ComparisonGrid } from "@/components/landing/ComparisonGrid";
import { FeaturesSection } from "@/components/landing/FeaturesSection";
import { PersonasSection } from "@/components/landing/PersonasSection";
import { CTASection } from "@/components/landing/CTASection";
import { Footer } from "@/components/landing/Footer";

export default function Home() {
  return (
    <>
      <Navbar />
      <main>
        <HeroSection />
        <HowItWorks />
        <ComparisonGrid />
        <FeaturesSection />
        <PersonasSection />
        <CTASection />
        <Footer />
      </main>
    </>
  );
}
