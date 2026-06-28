"use client";

import { Sidebar } from "@/components/layout/sidebar";
import { DiagramCanvas } from "@/components/layout/diagram-canvas";
import { RightPanel } from "@/components/layout/right-panel";

export default function Home() {
  return (
    <div className="flex h-full w-full">
      <Sidebar />
      <DiagramCanvas />
      <RightPanel />
    </div>
  );
}
