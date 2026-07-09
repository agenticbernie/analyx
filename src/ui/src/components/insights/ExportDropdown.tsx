"use client";

import { useState, useRef, useEffect } from "react";
import { Download } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useToastStore } from "@/store/toastStore";

const exportFormats = [
  { id: "spss", label: "SPSS (.sps)" },
  { id: "stata", label: "Stata (.do)" },
  { id: "amos", label: "AMOS (.amw)" },
  { id: "apa", label: "APA Report (.md)" },
  { id: "correlation", label: "Correlation Matrix (.csv)" },
];

export function ExportDropdown() {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  const addToast = useToastStore((s) => s.addToast);

  useEffect(() => {
    const handler = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) {
        setOpen(false);
      }
    };
    document.addEventListener("mousedown", handler);
    return () => document.removeEventListener("mousedown", handler);
  }, []);

  const handleExport = (id: string) => {
    setOpen(false);
    addToast({ message: `Exporting ${id.toUpperCase()}... (backend integration coming soon)`, type: "info" });
  };

  return (
    <div ref={ref} className="relative">
      <Button variant="outline" size="sm" onClick={() => setOpen(!open)}>
        <Download className="mr-1 h-3.5 w-3.5" />
        Export
      </Button>
      {open && (
        <div className="absolute right-0 top-full z-50 mt-1 min-w-44 overflow-hidden rounded-xl border border-border-primary bg-bg-elevated shadow-lg">
          {exportFormats.map((fmt) => (
            <button
              key={fmt.id}
              onClick={() => handleExport(fmt.id)}
              className="flex w-full items-center px-4 py-2.5 text-left text-sm transition-colors hover:bg-bg-muted"
            >
              {fmt.label}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}