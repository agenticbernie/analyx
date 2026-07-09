"use client";

import { useCallback, useMemo, useRef, useEffect, useState } from "react";
import {
  ReactFlow,
  Background,
  Controls,
  MiniMap,
  type Node,
  type Edge,
  type OnNodesChange,
  type OnEdgesChange,
  type OnConnect,
  type Connection,
  type EdgeChange,
  type NodeChange,
  applyNodeChanges,
  applyEdgeChanges,
  useNodesState,
  useEdgesState,
  MarkerType,
  ReactFlowProvider,
  addEdge,
  reconnectEdge,
  type OnReconnect,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { VariablePalette } from "@/components/model/VariablePalette";
import { ModelToolbar } from "@/components/model/ModelToolbar";
import { nodeTypes } from "@/components/diagram/nodeTypes";
import { getLayoutedElements } from "@/components/diagram/layout";
import { useStore } from "@/store";
import { useToastStore } from "@/store/toastStore";
import {
  useCreateAnalyzeWithRetryJob,
  useJob,
  useJobEvents,
  useJobResult,
} from "@/hooks/useApi";
import { saveActiveJob, isTerminalJobStatus } from "@/lib/jobs";

let edgeCounter = 0;
function nextEdgeId() {
  edgeCounter += 1;
  return `e-${edgeCounter}`;
}

function ModelBuilderInner() {
  const pathDiagram = useStore((s) => s.pathDiagram);
  const addEdgeAction = useStore((s) => s.addEdge);
  const addChatMessage = useStore((s) => s.addChatMessage);
  const setAnalysisResults = useStore((s) => s.setAnalysisResults);
  const addToast = useToastStore((s) => s.addToast);

  const [analysisJobId, setAnalysisJobId] = useState<string | null>(null);
  const [isAnalyzing, setIsAnalyzing] = useState(false);
  const analyzeWithRetryJob = useCreateAnalyzeWithRetryJob();
  const analysisJob = useJob(analysisJobId);
  const analysisEvents = useJobEvents(analysisJobId, analysisJob.data?.status);
  const analysisResult = useJobResult(analysisJobId, analysisJob.data?.status);
  const latestEvent = analysisEvents.data?.[analysisEvents.data.length - 1];
  const terminalHandledRef = useRef<string | null>(null);

  const flowNodes: Node[] = useMemo(
    () =>
      pathDiagram.nodes.map((n) => ({
        id: n.id,
        type: "variable",
        position: { x: 0, y: 0 },
        data: { label: n.label, variableType: n.type },
      })),
    [pathDiagram.nodes]
  );

  const flowEdges: Edge[] = useMemo(
    () =>
      pathDiagram.edges.map((e, i) => ({
        id: `e-${i}`,
        source: e.source_id,
        target: e.target_id,
        label: e.hypothesis_label,
        type: "smoothstep",
        markerEnd: { type: MarkerType.ArrowClosed, width: 18, height: 18 },
        style: { stroke: "#71717a", strokeWidth: 2 },
        labelStyle: { fontSize: 11, fontWeight: 500, fill: "#71717a" },
        reconnectable: true,
      })),
    [pathDiagram.edges]
  );

  const layouted = useMemo(() => getLayoutedElements(flowNodes, flowEdges), [flowNodes, flowEdges]);
  const [nodes, setNodes] = useNodesState(layouted.nodes);
  const [edges, setEdges] = useEdgesState(layouted.edges);

  useEffect(() => {
    setNodes(layouted.nodes);
    setEdges(layouted.edges);
  }, [pathDiagram, layouted, setNodes, setEdges]);

  const handleNodesChange: OnNodesChange = useCallback(
    (changes: NodeChange[]) => setNodes((nds) => applyNodeChanges(changes, nds)),
    [setNodes]
  );

  const handleEdgesChange: OnEdgesChange = useCallback(
    (changes: EdgeChange[]) => {
      for (const c of changes) {
        if (c.type === "remove") {
          const edge = edges.find((e) => e.id === c.id);
          if (edge) useStore.getState().removeEdge(edge.source, edge.target);
        }
      }
      setEdges((eds) => applyEdgeChanges(changes, eds));
    },
    [setEdges, edges]
  );

  const handleReconnect: OnReconnect = useCallback(
    (oldEdge: Edge, newConnection: Connection) => {
      setEdges((eds) => reconnectEdge(oldEdge, newConnection, eds));
      useStore.getState().removeEdge(oldEdge.source, oldEdge.target);
      if (newConnection.source && newConnection.target)
        useStore.getState().addEdge({ source_id: newConnection.source, target_id: newConnection.target, hypothesis_label: oldEdge.label as string });
    },
    [setEdges]
  );

  const handleConnect: OnConnect = useCallback(
    (connection: Connection) => {
      if (!connection.source || !connection.target || connection.source === connection.target) return;
      const exists = edges.some((e) => e.source === connection.source && e.target === connection.target);
      if (exists) return;
      const id = nextEdgeId();
      setEdges((eds) => addEdge({ ...connection, id, label: `H${edges.length + 1}` }, eds));
      addEdgeAction({ source_id: connection.source, target_id: connection.target, hypothesis_label: `H${edges.length + 1}` });
    },
    [setEdges, edges, addEdgeAction]
  );

  const handleReLayout = useCallback(() => {
    const { nodes: rel } = getLayoutedElements(nodes, edges);
    setNodes(rel);
  }, [nodes, edges, setNodes]);

  // Handle terminal job result
  useEffect(() => {
    const status = analysisJob.data?.status;
    if (!analysisJobId || !status || !isTerminalJobStatus(status) || !analysisResult.data) return;
    const key = `${analysisJobId}:${status}`;
    if (terminalHandledRef.current === key) return;
    terminalHandledRef.current = key;
    setIsAnalyzing(false);

    const payload = analysisResult.data.result as Record<string, unknown>;
    if (status === "completed" || status === "completed_with_warnings") {
      const resultPayload = payload as {
        status?: string; coefficients?: Record<string, number>;
        p_values?: Record<string, number>; fit_indices?: Record<string, number>;
        error_message?: string | null; execution_time_ms?: number;
      };
      const finalResult = "final_result" in payload
        ? (payload as { final_result: typeof resultPayload }).final_result
        : resultPayload;
      if (finalResult?.coefficients) {
        setAnalysisResults(finalResult as import("@/store").AnalysisResult);
        addChatMessage({
          id: crypto.randomUUID(), role: "assistant", text: "", timestamp: Date.now(),
          type: "sem-results",
          analysisResult: finalResult as import("@/store").AnalysisResult,
        });
        addToast({ message: "Analysis results ready. Check the conversation.", type: "success" });
      }
    } else {
      addToast({ message: `Analysis failed: ${analysisJob.data?.error_message || "Unknown error"}`, type: "error" });
    }
  }, [analysisJob.data, analysisJobId, analysisResult.data, latestEvent, addChatMessage, setAnalysisResults, addToast]);

  const handleAnalyze = useCallback(() => {
    const store = useStore.getState();
    const e = store.pathDiagram.edges;
    const n = store.pathDiagram.nodes;
    if (e.length === 0 || n.length === 0) { addToast({ message: "Add variables and connect them first.", type: "info" }); return; }
    if (!store.csvFile || !store.uploadedDataset) { addToast({ message: "Upload a dataset first.", type: "info" }); return; }

    const depVar = n.find((x) => x.type === "DEPENDENT");
    if (!depVar) { addToast({ message: "Add a dependent variable.", type: "info" }); return; }

    const indepVars = n.filter((x) => x.type === "INDEPENDENT" || x.type === "CONTROL").map((x) => x.label);
    const mediatorVars = n.filter((x) => x.type === "MEDIATOR").map((x) => x.label);
    const syntax = [`${depVar.label} ~ ${[...indepVars, ...mediatorVars].join(" + ")}`];
    if (mediatorVars.length > 0 && indepVars.length > 0) {
      for (const mv of mediatorVars) syntax.push(`${mv} ~ ${indepVars.join(" + ")}`);
    }

    terminalHandledRef.current = null;
    setIsAnalyzing(true);

    analyzeWithRetryJob.mutate(
      {
        method: "pls_sem",
        model_syntax: syntax.join("\n"),
        data_file_path: store.csvFile ?? "",
        options: { dataset_id: store.uploadedDataset.dataset_id, storage_backend: store.uploadedDataset.storage_backend },
        max_retries: 2,
      },
      {
        onSuccess: (job) => {
          setAnalysisJobId(job.job_id);
          saveActiveJob({ job_id: job.job_id, job_type: "analyze_with_retry", status: job.status, mode: job.mode, estimated_time_range: job.estimated_time_range, local_created_at: Date.now() });
          addToast({ message: `Analysis started (est. ${job.estimated_time_range || "~1 min"}).`, type: "success" });
        },
      }
    );
  }, [analyzeWithRetryJob, addToast]);

  const canAnalyze = pathDiagram.nodes.length > 0 && pathDiagram.edges.length > 0 && pathDiagram.nodes.some((n) => n.type === "DEPENDENT");

  return (
    <div className="flex h-full">
      <VariablePalette />
      <div className="flex flex-1 flex-col">
        <ModelToolbar
          onAnalyze={handleAnalyze}
          onReLayout={handleReLayout}
          onExport={() => addToast({ message: "Export coming in full integration.", type: "info" })}
          isAnalyzing={isAnalyzing}
          canAnalyze={canAnalyze}
        />
        <div className="relative flex-1">
          {!isAnalyzing && pathDiagram.nodes.length === 0 && (
            <div className="absolute inset-0 z-10 flex items-center justify-center pointer-events-none">
              <div className="rounded-xl border border-dashed border-border-primary bg-bg-muted/80 px-8 py-10 text-center">
                <p className="text-sm font-medium text-text-secondary">No variables yet</p>
                <p className="mt-1 text-xs text-text-tertiary">
                  Add variables from the left panel, then connect them with hypotheses.
                </p>
              </div>
            </div>
          )}
          <ReactFlow
            nodes={nodes}
            edges={edges}
            onNodesChange={handleNodesChange}
            onEdgesChange={handleEdgesChange}
            onConnect={handleConnect}
            onReconnect={handleReconnect}
            nodeTypes={nodeTypes}
            fitView
            deleteKeyCode={["Backspace", "Delete"]}
            connectionLineStyle={{ stroke: "#71717a", strokeWidth: 2 }}
            defaultEdgeOptions={{ type: "smoothstep", markerEnd: { type: MarkerType.ArrowClosed, width: 18, height: 18 }, style: { strokeWidth: 2 } }}
          >
            <Background color="#e4e4e7" gap={20} />
            <Controls className="!rounded-lg !border-border-primary !shadow-sm" />
            <MiniMap
              nodeStrokeWidth={3}
              maskColor="rgba(0,0,0,0.06)"
              style={{ borderRadius: 8 }}
              pannable
              zoomable
              nodeColor={(n) => {
                const t = (n.data as { variableType?: string })?.variableType;
                if (t === "INDEPENDENT") return "#3b82f6";
                if (t === "MEDIATOR") return "#f59e0b";
                if (t === "DEPENDENT") return "#22c55e";
                if (t === "CONTROL") return "#a855f7";
                return "#71717a";
              }}
            />
          </ReactFlow>
        </div>
      </div>
    </div>
  );
}

export default function ModelBuilderPage() {
  return (
    <ReactFlowProvider>
      <ModelBuilderInner />
    </ReactFlowProvider>
  );
}