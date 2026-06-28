"use client";

import { create } from "zustand";
import axios from "axios";

const api = axios.create({
  baseURL: process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000",
  timeout: 10000,
});

export interface ModelConfig {
  id: string;
  provider: string;
  name: string;
  status: "online_verified" | "rate_limit_prone" | "offline";
  best_for: string;
  notes: string;
  context_length: number | null;
  tier: "power" | "safety_net";
  tag: string;
}

interface ModelStore {
  selectedMode: "auto" | "manual";
  selectedModelId: string | null;
  availableModels: ModelConfig[];
  recommendedModel: ModelConfig | null;
  isLoading: boolean;
  error: string | null;
  lastFetched: number | null;

  setMode: (mode: "auto" | "manual") => void;
  setModel: (modelId: string) => void;
  fetchModels: () => Promise<void>;
  fetchRecommendation: (taskType?: string) => Promise<void>;
}

export const useModelStore = create<ModelStore>((set, get) => ({
  selectedMode: "auto",
  selectedModelId: null,
  availableModels: [],
  recommendedModel: null,
  isLoading: false,
  error: null,
  lastFetched: null,

  setMode: (mode) => set({ selectedMode: mode }),

  setModel: (modelId) => set({ selectedModelId: modelId }),

  fetchModels: async () => {
    set({ isLoading: true, error: null });
    try {
      const { data } = await api.get<ModelConfig[]>("/api/v1/models");
      set({
        availableModels: data,
        isLoading: false,
        lastFetched: Date.now(),
      });
      if (!get().selectedModelId && data.length > 0) {
        set({ selectedModelId: data[0].id });
      }
    } catch (err: unknown) {
      const msg =
        err instanceof Error ? err.message : "Failed to fetch models";
      set({ isLoading: false, error: msg });
    }
  },

  fetchRecommendation: async (taskType = "chat") => {
    set({ isLoading: true, error: null });
    try {
      const { data } = await api.get<ModelConfig>(
        `/api/v1/models/recommend?task_type=${encodeURIComponent(taskType)}`,
      );
      set({ recommendedModel: data, isLoading: false });
    } catch (err: unknown) {
      const msg =
        err instanceof Error ? err.message : "Failed to get recommendation";
      set({ isLoading: false, error: msg });
    }
  },
}));
