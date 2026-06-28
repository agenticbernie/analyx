"use client";

import { memo } from "react";
import { Handle, Position, type NodeProps } from "@xyflow/react";

export type VariableNodeData = {
  label: string;
  variableType: "INDEPENDENT" | "MEDIATOR" | "DEPENDENT" | "CONTROL";
};

const typeConfig: Record<string, { bg: string; border: string; headerBg: string; label: string; textColor: string }> = {
  INDEPENDENT: {
    bg: "#dbeafe",
    border: "#3b82f6",
    headerBg: "#3b82f6",
    label: "Independent",
    textColor: "#1e40af",
  },
  MEDIATOR: {
    bg: "#fef3c7",
    border: "#f59e0b",
    headerBg: "#f59e0b",
    label: "Mediator",
    textColor: "#92400e",
  },
  DEPENDENT: {
    bg: "#dcfce7",
    border: "#22c55e",
    headerBg: "#22c55e",
    label: "Dependent",
    textColor: "#166534",
  },
  CONTROL: {
    bg: "#f3e8ff",
    border: "#a855f7",
    headerBg: "#a855f7",
    label: "Control",
    textColor: "#6b21a8",
  },
};

function VariableNode({ data, selected }: NodeProps) {
  const d = data as unknown as VariableNodeData;
  const config = typeConfig[d.variableType] ?? typeConfig.INDEPENDENT;

  return (
    <div
      className="group"
      style={{
        background: config.bg,
        border: `2px solid ${selected ? "#18181b" : config.border}`,
        borderRadius: 12,
        minWidth: 160,
        boxShadow: selected
          ? "0 0 0 2px #18181b, 0 4px 12px rgba(0,0,0,0.15)"
          : "0 1px 4px rgba(0,0,0,0.08)",
        transition: "box-shadow 0.15s, border-color 0.15s",
        cursor: "grab",
      }}
    >
      <Handle
        type="target"
        position={Position.Left}
        style={{
          width: 10,
          height: 10,
          border: `2px solid ${config.border}`,
          background: "#fff",
          left: -5,
        }}
      />

      <div
        style={{
          background: config.headerBg,
          padding: "4px 14px",
          borderRadius: "10px 10px 0 0",
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          gap: 8,
        }}
      >
        <span
          style={{
            fontSize: 10,
            fontWeight: 600,
            color: "#fff",
            textTransform: "uppercase",
            letterSpacing: "0.05em",
          }}
        >
          {config.label}
        </span>
      </div>

      <div
        style={{
          padding: "10px 14px 12px",
          fontSize: 14,
          fontWeight: 600,
          color: config.textColor,
          lineHeight: 1.3,
        }}
      >
        {d.label}
      </div>

      <Handle
        type="source"
        position={Position.Right}
        style={{
          width: 10,
          height: 10,
          border: `2px solid ${config.border}`,
          background: "#fff",
          right: -5,
        }}
      />
    </div>
  );
}

export default memo(VariableNode);
