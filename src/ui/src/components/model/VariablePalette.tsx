"use client";

import { useState } from "react";
import { Plus, X } from "lucide-react";
import { useStore } from "@/store";
import { Button } from "@/components/ui/button";

const variableTypes = [
  { value: "INDEPENDENT", label: "Independent", color: "bg-blue-500" },
  { value: "MEDIATOR", label: "Mediator", color: "bg-amber-500" },
  { value: "DEPENDENT", label: "Dependent", color: "bg-green-500" },
  { value: "CONTROL", label: "Control", color: "bg-purple-500" },
] as const;

export function VariablePalette() {
  const [name, setName] = useState("");
  const [type, setType] = useState<string>("INDEPENDENT");
  const addNode = useStore((s) => s.addNode);
  const pathDiagram = useStore((s) => s.pathDiagram);

  const handleAdd = () => {
    const label = name.trim();
    if (!label) return;
    const id = `var-${label.toLowerCase().replace(/\s+/g, "-")}-${Date.now()}`;
    addNode({ id, label, type: type as "INDEPENDENT" | "MEDIATOR" | "DEPENDENT" | "CONTROL" });
    setName("");
  };

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "Enter") handleAdd();
  };

  return (
    <div className="flex h-full flex-col border-r border-border-primary bg-bg-muted">
      <div className="border-b border-border-primary px-4 py-3">
        <h2 className="text-xs font-medium uppercase tracking-wider text-text-tertiary">
          Variables
        </h2>
      </div>

      {/* Add variable form */}
      <div className="border-b border-border-secondary px-4 py-4">
        <div className="mb-3 flex gap-2">
          {variableTypes.map((vt) => (
            <button
              key={vt.value}
              onClick={() => setType(vt.value)}
              className={`flex h-7 items-center rounded-md px-2 text-[11px] font-medium transition-colors ${
                type === vt.value
                  ? "bg-accent text-white"
                  : "bg-bg-elevated text-text-secondary hover:bg-border-primary"
              }`}
            >
              {vt.label}
            </button>
          ))}
        </div>
        <div className="flex gap-2">
          <input
            value={name}
            onChange={(e) => setName(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder="Variable name..."
            className="min-w-0 flex-1 rounded-lg border border-border-primary bg-bg-primary px-3 py-1.5 text-sm outline-none transition-colors focus:border-accent"
          />
          <Button size="sm" onClick={handleAdd} disabled={!name.trim()}>
            <Plus className="h-3.5 w-3.5" />
          </Button>
        </div>
      </div>

      {/* Variable list */}
      <div className="flex-1 overflow-y-auto p-3">
        {pathDiagram.nodes.length === 0 ? (
          <p className="py-8 text-center text-xs text-text-tertiary">
            No variables yet. Add one above.
          </p>
        ) : (
          <div className="space-y-1">
            {pathDiagram.nodes.map((n) => {
              const vt = variableTypes.find((t) => t.value === n.type);
              return (
                <div
                  key={n.id}
                  className="group flex items-center gap-3 rounded-lg px-3 py-2 text-sm transition-colors hover:bg-bg-elevated"
                >
                  <span
                    className={`h-2 w-2 shrink-0 rounded-full ${vt?.color || "bg-text-tertiary"}`}
                  />
                  <span className="flex-1 truncate text-text-primary">{n.label}</span>
                  <span className="text-[11px] text-text-tertiary">{vt?.label}</span>
                  <button
                    onClick={() => {
                      const store = useStore.getState();
                      store.setPathDiagram({
                        nodes: store.pathDiagram.nodes.filter((x) => x.id !== n.id),
                        edges: store.pathDiagram.edges.filter(
                          (e) => e.source_id !== n.id && e.target_id !== n.id
                        ),
                      });
                    }}
                    className="hidden shrink-0 text-text-tertiary hover:text-error group-hover:block"
                    aria-label={`Remove ${n.label}`}
                  >
                    <X className="h-3.5 w-3.5" />
                  </button>
                </div>
              );
            })}
          </div>
        )}
      </div>

      <div className="border-t border-border-secondary p-3 text-[11px] leading-relaxed text-text-tertiary">
        Drag from right handle to create a hypothesis path.
      </div>
    </div>
  );
}