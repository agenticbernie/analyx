"use client";

import axios from "axios";
import { create } from "zustand";

const MODEL_OPTION_STORAGE_KEY = "bernorix.selected-model-option.v1";

const api = axios.create({
  baseURL: process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000",
  timeout: 10000,
});

export interface ModelOption {
  value: string;
  label: string;
  recommended_for: string[];
  is_default: boolean;
}

interface ModelStore {
  selectedModelOption: string;
  modelOptions: ModelOption[];
  isLoading: boolean;
  error: string | null;

  fetchModelOptions: () => Promise<void>;
  setSelectedModelOption: (value: string) => void;
}

function readStoredModelOption(): string | null {
  if (typeof window === "undefined") return null;
  try {
    return window.localStorage.getItem(MODEL_OPTION_STORAGE_KEY);
  } catch {
    return null;
  }
}

function writeStoredModelOption(value: string) {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.setItem(MODEL_OPTION_STORAGE_KEY, value);
  } catch {
    // Ignore localStorage failures.
  }
}

export const useModelStore = create<ModelStore>((set, get) => ({
  selectedModelOption: readStoredModelOption() || "openai-recommended",
  modelOptions: [],
  isLoading: false,
  error: null,

  fetchModelOptions: async () => {
    set({ isLoading: true, error: null });
    try {
      const { data } = await api.get<ModelOption[]>("/api/v1/models/options");
      const stored = readStoredModelOption();
      const defaultOption = data.find((item) => item.is_default) ?? data[0] ?? null;
      const nextSelected = stored && data.some((item) => item.value === stored)
        ? stored
        : defaultOption?.value || "openai-recommended";

      set({
        modelOptions: data,
        selectedModelOption: nextSelected,
        isLoading: false,
      });
      writeStoredModelOption(nextSelected);
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : "Failed to fetch model options";
      set({ isLoading: false, error: msg });
    }
  },

  setSelectedModelOption: (value: string) => {
    set({ selectedModelOption: value });
    writeStoredModelOption(value);
    const currentOptions = get().modelOptions;
    if (currentOptions.length > 0 && !currentOptions.some((item) => item.value === value)) {
      set({
        selectedModelOption:
          currentOptions.find((item) => item.is_default)?.value ||
          currentOptions[0].value,
      });
    }
  },
}));
