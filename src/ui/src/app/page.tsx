"use client";

import { Sidebar } from "@/components/layout/sidebar";
import { DiagramCanvas } from "@/components/layout/diagram-canvas";
import { RightPanel } from "@/components/layout/right-panel";
import { DatasetPreview } from "@/components/dataset/DatasetPreview";
import { useStore } from "@/store";

export default function Home() {
  const uploadedDataset = useStore((s) => s.uploadedDataset);

  return (
    <div className="flex h-full w-full">
      <Sidebar />
      {uploadedDataset ? <DatasetPreview /> : <DiagramCanvas />}
      <RightPanel />
    </div>
  );
}
