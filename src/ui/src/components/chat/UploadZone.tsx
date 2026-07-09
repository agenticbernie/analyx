"use client";

import { useRef, type ChangeEvent, type DragEvent } from "react";
import { Upload } from "lucide-react";
import { useDatasetUpload } from "@/hooks/useDatasetUpload";
import { useStore } from "@/store";

export function UploadZone() {
  const inputRef = useRef<HTMLInputElement>(null);
  const { upload, isUploading, progressPercent } = useDatasetUpload();
  const chatMessages = useStore((s) => s.chatMessages);

  const handleFile = (file: File) => {
    if (file) upload(file);
  };

  const handleChange = (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (file) handleFile(file);
    e.target.value = "";
  };

  const handleDrop = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    const file = e.dataTransfer.files?.[0];
    if (file) handleFile(file);
  };

  const welcomeMessage = chatMessages.find((m) => m.id === "welcome");

  return (
    <div className="flex flex-col items-center justify-center py-16">
      {welcomeMessage && (
        <div className="mb-10 max-w-lg text-center">
          <p className="text-base leading-relaxed text-text-primary whitespace-pre-wrap">
            {welcomeMessage.text}
          </p>
        </div>
      )}

      <div
        onDrop={handleDrop}
        onDragOver={(e) => e.preventDefault()}
        onClick={() => inputRef.current?.click()}
        className="flex w-full max-w-lg cursor-pointer flex-col items-center gap-4 rounded-xl border-2 border-dashed border-border-primary px-8 py-12 transition-colors hover:border-accent hover:bg-accent-subtle/50"
      >
        <div className="flex h-12 w-12 items-center justify-center rounded-full bg-accent-subtle">
          <Upload className="h-5 w-5 text-accent" />
        </div>
        <div className="text-center">
          <p className="text-sm font-medium text-text-primary">
            {isUploading ? "Uploading..." : "Click to upload or drag and drop"}
          </p>
          <p className="mt-1 text-xs text-text-tertiary">
            CSV, XLS, or XLSX &middot; Max 25 MB
          </p>
        </div>
        {progressPercent !== null && (
          <div className="h-1 w-full max-w-40 overflow-hidden rounded-full bg-border-primary">
            <div
              className="h-full rounded-full bg-accent transition-all duration-300"
              style={{ width: `${Math.min(100, progressPercent)}%` }}
            />
          </div>
        )}
      </div>

      <input
        ref={inputRef}
        type="file"
        accept=".csv,.xls,.xlsx"
        onChange={handleChange}
        className="hidden"
        aria-hidden="true"
      />
    </div>
  );
}
