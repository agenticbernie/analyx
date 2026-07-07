"use client";

import { useCallback, useMemo, useRef, useEffect } from "react";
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
import { Button } from "@/components/ui/button";
import { useStore } from "@/store";
import { useModelStore } from "@/store/modelStore";
import { Play, Download, LayoutGrid } from "lucide-react";
import { nodeTypes } from "@/components/diagram/nodeTypes";
import { getLayoutedElements } from "@/components/diagram/layout";
import { useCreateAnalyzeJob } from "@/hooks/useApi";
import { saveActiveJob } from "@/lib/jobs";
import { useToastStore } from "@/store/toastStore";

let edgeCounter = 0;

function getNextEdgeId(): string {
  edgeCounter += 1;
  return `e-${edgeCounter}`;
}

function storeToFlowNodes(pathDiagram: ReturnType<typeof useStore.getState>["pathDiagram"]): Node[] {
  return pathDiagram.nodes.map((n) => ({
    id: n.id,
    type: "variable",
    position: { x: 0, y: 0 },
    data: {
      label: n.label,
      variableType: n.type,
    },
  }));
}

function storeToFlowEdges(pathDiagram: ReturnType<typeof useStore.getState>["pathDiagram"]): Edge[] {
  return pathDiagram.edges.map((e, i) => ({
    id: `e-${i}`,
    source: e.source_id,
    target: e.target_id,
    label: e.hypothesis_label,
    type: "smoothstep",
    markerEnd: { type: MarkerType.ArrowClosed, width: 18, height: 18 },
    style: { stroke: "#71717a", strokeWidth: 2 },
    labelStyle: { fontSize: 11, fontWeight: 500, fill: "#71717a" },
    reconnectable: true,
  }));
}

function DiagramCanvasInner() {
  const pathDiagram = useStore((s) => s.pathDiagram);
  const setUIState = useStore((s) => s.setUIState);
  const addEdgeAction = useStore((s) => s.addEdge);
  const prevDiagramRef = useRef(pathDiagram);

  const flowNodes = useMemo(() => storeToFlowNodes(pathDiagram), [pathDiagram]);
  const flowEdges = useMemo(() => storeToFlowEdges(pathDiagram), [pathDiagram]);

  const layouted = useMemo(
    () => getLayoutedElements(flowNodes, flowEdges),
    [flowNodes, flowEdges]
  );

  const [nodes, setNodes] = useNodesState(layouted.nodes);
  const [edges, setEdges] = useEdgesState(layouted.edges);

  useEffect(() => {
    if (prevDiagramRef.current !== pathDiagram) {
      setNodes(layouted.nodes);
      setEdges(layouted.edges);
      prevDiagramRef.current = pathDiagram;
    }
  }, [pathDiagram, layouted, setNodes, setEdges]);

  const handleNodesChange: OnNodesChange = useCallback(
    (changes: NodeChange[]) => {
      setNodes((nds) => applyNodeChanges(changes, nds));
    },
    [setNodes]
  );

  const handleEdgesChange: OnEdgesChange = useCallback(
    (changes: EdgeChange[]) => {
      for (const c of changes) {
        if (c.type === "remove") {
          const edge = edges.find((e) => e.id === c.id);
          if (edge) {
            useStore.getState().removeEdge(edge.source, edge.target);
          }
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
      if (newConnection.source && newConnection.target) {
        useStore.getState().addEdge({
          source_id: newConnection.source,
          target_id: newConnection.target,
          hypothesis_label: oldEdge.label as string,
        });
      }
    },
    [setEdges]
  );

  const handleConnect: OnConnect = useCallback(
    (connection: Connection) => {
      if (!connection.source || !connection.target) return;
      if (connection.source === connection.target) return;
      const alreadyExists = edges.some(
        (e) => e.source === connection.source && e.target === connection.target
      );
      if (alreadyExists) return;
      const id = getNextEdgeId();
      setEdges((eds) =>
        addEdge(
          { ...connection, id, label: `H${edges.length + 1}` },
          eds
        )
      );
      addEdgeAction({
        source_id: connection.source,
        target_id: connection.target,
        hypothesis_label: `H${edges.length + 1}`,
      });
    },
    [setEdges, edges, addEdgeAction]
  );

  const analyzeMutation = useCreateAnalyzeJob();
  const addToast = useToastStore((s) => s.addToast);

  const pathDiagramNodes = useStore((s) => s.pathDiagram.nodes);
  const pathDiagramEdges = useStore((s) => s.pathDiagram.edges);
  const isExtracting = useStore((s) => s.uiState.isExtracting);
  const csvFile = useStore((s) => s.csvFile);
  const uploadedDataset = useStore((s) => s.uploadedDataset);
  const selectedModelOption = useModelStore((s) => s.selectedModelOption);
  const canAnalyze = pathDiagramNodes.length > 0 && pathDiagramEdges.length > 0;
  const hasDepVar = pathDiagramNodes.some((n) => n.type === "DEPENDENT");

  let disableReason = "";
  if (isExtracting) {
    disableReason = "Extracting variables from paper…";
  } else if (analyzeMutation.isPending) {
    disableReason = "Analysis is running…";
  } else if (pathDiagramNodes.length === 0 && pathDiagramEdges.length === 0) {
    disableReason = "Add variables and connect them with hypotheses to run analysis";
  } else if (pathDiagramNodes.length === 0) {
    disableReason = "Add at least one variable to the diagram";
  } else if (pathDiagramEdges.length === 0) {
    disableReason = "Connect variables with hypotheses to run analysis";
  } else if (!hasDepVar) {
    disableReason = "Add a dependent (outcome) variable to the diagram";
  }

  console.log("[Analyze Button State]", {
    nodes: pathDiagramNodes.length,
    edges: pathDiagramEdges.length,
    hasDepVar,
    isPending: analyzeMutation.isPending,
    isExtracting,
    csvFile: !!csvFile,
    uploadedDataset: uploadedDataset?.filename,
    canAnalyze,
  });

  const handleAnalyze = useCallback(() => {
    const store = useStore.getState();
    const edges = store.pathDiagram.edges;
    const nodes = store.pathDiagram.nodes;
    if (edges.length === 0 || nodes.length === 0) {
      addToast({ message: "Add variables and hypotheses to the path diagram first.", type: "info" });
      return;
    }

    if (!store.csvFile || !store.uploadedDataset) {
      addToast({ message: "Upload a dataset (CSV/XLS/XLSX) to run quantitative analysis.", type: "info" });
      return;
    }
    const dataset = store.uploadedDataset;

    const depVar = nodes.find((n) => n.type === "DEPENDENT");
    if (!depVar) return;

    const indepVars = nodes
      .filter((n) => n.type === "INDEPENDENT" || n.type === "CONTROL")
      .map((n) => n.label);
    const mediatorVars = nodes
      .filter((n) => n.type === "MEDIATOR")
      .map((n) => n.label);

    const syntaxParts: string[] = [];
    syntaxParts.push(`${depVar.label} ~ ${[...indepVars, ...mediatorVars].join(" + ")}`);
    if (mediatorVars.length > 0 && indepVars.length > 0) {
      for (const mv of mediatorVars) {
        syntaxParts.push(`${mv} ~ ${indepVars.join(" + ")}`);
      }
    }

    const storeNow = useStore.getState();
    analyzeMutation.mutate(
      {
        method: "pls_sem",
        model_syntax: syntaxParts.join("\n"),
        data_file_path: storeNow.csvFile ?? "",
        options: {
          dataset_id: dataset.dataset_id,
          storage_backend: dataset.storage_backend,
        },
        model_option: selectedModelOption,
      },
      {
        onSuccess: (job) => {
          saveActiveJob({
            job_id: job.job_id,
            job_type: "analyze",
            status: job.status,
            mode: job.mode,
            estimated_time_range: job.estimated_time_range,
            local_created_at: Date.now(),
          });
          setUIState({ activeView: "results" });
          addToast({
            message: `Analyx started this analysis in the background. Estimated time: ${job.estimated_time_range ?? "about a minute"}.`,
            type: "success",
          });
        },
      }
    );
  }, [analyzeMutation, addToast, selectedModelOption]);

  const handleReLayout = useCallback(() => {
    const { nodes: relayoutedNodes } = getLayoutedElements(
      nodes,
      edges
    );
    setNodes(relayoutedNodes);
  }, [nodes, edges, setNodes]);

  return (
    <div className="flex flex-1 flex-col">
      <div className="flex items-center justify-between border-b border-zinc-200 bg-white px-4 py-2 dark:border-zinc-800 dark:bg-zinc-950">
        <h1 className="text-sm font-semibold text-zinc-500 uppercase tracking-wider">
          Model Builder
        </h1>
        <div className="flex items-center gap-2">
          <Button
            size="sm"
            variant="ghost"
            onClick={handleReLayout}
            title="Auto-layout diagram"
          >
            <LayoutGrid className="h-3.5 w-3.5" />
          </Button>
          <Button
            size="sm"
            variant="outline"
            onClick={handleAnalyze}
            disabled={!canAnalyze || analyzeMutation.isPending || isExtracting}
            title={disableReason}
            className={`relative${canAnalyze && !analyzeMutation.isPending && !isExtracting ? " animate-pulse-once" : ""}`}
          >
            <Play className={`mr-1 h-3.5 w-3.5${isExtracting ? " animate-pulse" : ""}`} />
            {isExtracting ? "Extracting…" : analyzeMutation.isPending ? "Starting…" : "Run SEM"}
          </Button>
          <Button size="sm" variant="ghost">
            <Download className="h-3.5 w-3.5" />
          </Button>
        </div>
      </div>

      <div className="relative flex-1">
        {isExtracting && (
          <div className="absolute inset-0 z-50 flex items-center justify-center bg-zinc-50/80 dark:bg-zinc-900/80">
            <div className="flex flex-col items-center gap-3">
              <div className="h-8 w-8 animate-spin rounded-full border-4 border-zinc-200 border-t-blue-500" />
              <p className="text-sm text-zinc-500">Extracting variables from paper…</p>
            </div>
          </div>
        )}
        {!isExtracting && pathDiagramNodes.length === 0 && pathDiagramEdges.length === 0 && (
          <div className="absolute inset-0 z-40 flex items-center justify-center pointer-events-none">
            <div className="flex flex-col items-center gap-2 rounded-xl border border-dashed border-zinc-300 bg-white/60 px-6 py-8 text-center dark:border-zinc-600 dark:bg-zinc-900/60">
              <p className="text-sm font-medium text-zinc-500 dark:text-zinc-400">
                No path diagram yet
              </p>
              <p className="text-xs text-zinc-400 dark:text-zinc-500 max-w-64">
                Upload a dataset in the sidebar to get started, then build a model with variables and hypotheses.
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
          attributionPosition="bottom-left"
          deleteKeyCode={["Backspace", "Delete"]}
          connectionLineStyle={{ stroke: "#71717a", strokeWidth: 2 }}
          defaultEdgeOptions={{
            type: "smoothstep",
            markerEnd: { type: MarkerType.ArrowClosed, width: 18, height: 18 },
            style: { strokeWidth: 2 },
          }}
        >
          <Background color="#e4e4e7" gap={20} />
          <Controls className="!rounded-lg !border-zinc-200 !shadow-sm" />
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
  );
}

export function DiagramCanvas() {
  return (
    <ReactFlowProvider>
      <DiagramCanvasInner />
    </ReactFlowProvider>
  );
}
