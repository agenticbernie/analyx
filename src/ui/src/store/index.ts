import { create } from "zustand";

// ── Types ──────────────────────────────────────────────────────

export interface Paper {
  id: string;
  title: string;
  authors?: string;
  chunksIndexed: number;
  uploadedAt: string;
}

export interface PathDiagramNode {
  id: string;
  label: string;
  type: "INDEPENDENT" | "MEDIATOR" | "DEPENDENT" | "CONTROL";
}

export interface PathDiagramEdge {
  source_id: string;
  target_id: string;
  hypothesis_label: string;
}

export interface PathDiagram {
  nodes: PathDiagramNode[];
  edges: PathDiagramEdge[];
}

export interface AnalysisCoefficients {
  [key: string]: number;
}

export interface AnalysisResult {
  status: "success" | "error";
  coefficients: AnalysisCoefficients;
  p_values: Record<string, number>;
  fit_indices: Record<string, number>;
  error_message: string | null;
  execution_time_ms: number;
}

export interface UploadedDataset {
  dataset_id: string;
  filename: string;
  file_size_bytes: number;
  storage_backend: "r2" | "local";
  data_file_path: string;
  content_type: string;
  created_at: string;
}

export interface UIState {
  sidebarOpen: boolean;
  rightPanelOpen: boolean;
  activeView: "diagram" | "results" | "chat";
  isAnalyzing: boolean;
  isExtracting: boolean;
  integrityMode: boolean;
}

export interface AnalysisSuggestion {
  title: string;
  description: string;
  suggested_syntax_change: string;
  confidence: number;
  attempt?: number;
}

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  text: string;
  timestamp: number;
  suggestion?: AnalysisSuggestion;
}

// ── Store interface ─────────────────────────────────────────────

interface AppStore {
  papers: Paper[];
  pathDiagram: PathDiagram;
  analysisResults: AnalysisResult | null;
  uploadedDataset: UploadedDataset | null;
  uiState: UIState;
  chatMessages: ChatMessage[];
  csvFile: string | null;

  // Actions
  addPaper: (paper: Paper) => void;
  removePaper: (id: string) => void;
  setPathDiagram: (diagram: PathDiagram) => void;
  addNode: (node: PathDiagramNode) => void;
  updateNode: (id: string, updates: Partial<PathDiagramNode>) => void;
  updateEdge: (source_id: string, target_id: string, updates: Partial<PathDiagramEdge>) => void;
  addEdge: (edge: PathDiagramEdge) => void;
  removeEdge: (source_id: string, target_id: string) => void;
  setAnalysisResults: (results: AnalysisResult | null) => void;
  setUIState: (state: Partial<UIState>) => void;
  setCsvFile: (path: string | null) => void;
  setUploadedDataset: (dataset: UploadedDataset | null) => void;
  addChatMessage: (msg: ChatMessage) => void;
  clearChat: () => void;
  reset: () => void;
}

// ── Defaults ────────────────────────────────────────────────────

const DEFAULT_DIAGRAM: PathDiagram = { nodes: [], edges: [] };
const DEFAULT_UI: UIState = {
  sidebarOpen: true,
  rightPanelOpen: true,
  activeView: "diagram",
  isAnalyzing: false,
  isExtracting: false,
  integrityMode: false,
};
const DEFAULT_CHAT_MESSAGE: ChatMessage = {
  id: "welcome",
  role: "assistant",
  text: "Hi! I'm Bernorix. You can ask me to modify the path diagram, run analyses, or suggest improvements.\n\n**Try:**\n• \"Add a control variable for Age\"\n• \"Add H1: Attitude → Intention\"\n• \"Analyze this model\"",
  timestamp: Date.now(),
};

// ── Store ───────────────────────────────────────────────────────

export const useStore = create<AppStore>((set) => ({
  papers: [],
  pathDiagram: DEFAULT_DIAGRAM,
  analysisResults: null,
  uploadedDataset: null,
  uiState: DEFAULT_UI,
  chatMessages: [DEFAULT_CHAT_MESSAGE],
  csvFile: null,

  addPaper: (paper) =>
    set((state) => ({ papers: [...state.papers, paper] })),

  removePaper: (id) =>
    set((state) => ({
      papers: state.papers.filter((p) => p.id !== id),
    })),

  setPathDiagram: (diagram) => set({ pathDiagram: diagram }),

  addNode: (node) =>
    set((state) => ({
      pathDiagram: {
        ...state.pathDiagram,
        nodes: [...state.pathDiagram.nodes, node],
      },
    })),

  updateNode: (id, updates) =>
    set((state) => ({
      pathDiagram: {
        ...state.pathDiagram,
        nodes: state.pathDiagram.nodes.map((n) =>
          n.id === id ? { ...n, ...updates } : n
        ),
      },
    })),

  updateEdge: (source_id, target_id, updates) =>
    set((state) => ({
      pathDiagram: {
        ...state.pathDiagram,
        edges: state.pathDiagram.edges.map((e) =>
          e.source_id === source_id && e.target_id === target_id
            ? { ...e, ...updates }
            : e
        ),
      },
    })),

  addEdge: (edge) =>
    set((state) => ({
      pathDiagram: {
        ...state.pathDiagram,
        edges: [...state.pathDiagram.edges, edge],
      },
    })),

  removeEdge: (source_id, target_id) =>
    set((state) => ({
      pathDiagram: {
        ...state.pathDiagram,
        edges: state.pathDiagram.edges.filter(
          (e) => !(e.source_id === source_id && e.target_id === target_id)
        ),
      },
    })),

  setAnalysisResults: (results) => set({ analysisResults: results }),

  setUIState: (partial) =>
    set((state) => ({
      uiState: { ...state.uiState, ...partial },
    })),

  setCsvFile: (path) => set({ csvFile: path }),

  setUploadedDataset: (dataset) =>
    set({
      uploadedDataset: dataset,
      csvFile: dataset?.data_file_path ?? null,
    }),

  addChatMessage: (msg) =>
    set((state) => ({
      chatMessages: [...state.chatMessages, msg],
    })),

  clearChat: () =>
    set({ chatMessages: [DEFAULT_CHAT_MESSAGE] }),

  reset: () =>
    set({
      papers: [],
      pathDiagram: DEFAULT_DIAGRAM,
      analysisResults: null,
      uploadedDataset: null,
      uiState: DEFAULT_UI,
      chatMessages: [DEFAULT_CHAT_MESSAGE],
      csvFile: null,
    }),
}));
