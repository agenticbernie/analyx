"use client";

import { AnimatePresence } from "framer-motion";
import { Bot, BarChart3 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { useStore } from "@/store";
import { AnalysisSkeleton } from "@/components/chat/AnalysisSkeleton";
import { ChatInterface } from "@/components/chat/ChatInterface";
import { BackgroundTasksSection } from "@/components/jobs/BackgroundTasksSection";

export function RightPanel() {
  const analysisResults = useStore((s) => s.analysisResults);
  const uiState = useStore((s) => s.uiState);
  const setUIState = useStore((s) => s.setUIState);

  return (
    <aside className="flex w-80 flex-col border-l border-zinc-200 bg-white dark:border-zinc-800 dark:bg-zinc-950">
      <div className="flex items-center gap-1 border-b border-zinc-200 px-3 py-2.5 dark:border-zinc-800">
        <Button
          variant={uiState.activeView === "results" ? "default" : "ghost"}
          size="sm"
          onClick={() => setUIState({ activeView: "results" })}
          className="text-xs"
        >
          <BarChart3 className="mr-1 h-3.5 w-3.5" />
          Results
        </Button>
        <Button
          variant={uiState.activeView === "chat" ? "default" : "ghost"}
          size="sm"
          onClick={() => setUIState({ activeView: "chat" })}
          className="text-xs"
        >
          <Bot className="mr-1 h-3.5 w-3.5" />
          Chat
        </Button>
      </div>

      <BackgroundTasksSection />

      {uiState.activeView === "results" && (
        <div className="flex-1 overflow-y-auto p-4">
          <AnimatePresence mode="wait">
            {uiState.isAnalyzing ? (
              <AnalysisSkeleton key="skeleton" />
            ) : analysisResults ? (
              <Card key="results">
                <CardHeader className="pb-2">
                  <CardTitle className="text-sm font-medium">
                    Analysis
                  </CardTitle>
                </CardHeader>
                <CardContent className="space-y-3 text-sm">
                  <div className="flex items-center gap-2">
                    <span
                      className={`inline-block h-2 w-2 rounded-full ${
                        analysisResults.status === "success"
                          ? "bg-green-500"
                          : "bg-red-500"
                      }`}
                    />
                    <span className="font-medium capitalize">
                      {analysisResults.status}
                    </span>
                    <span className="text-zinc-400">
                      {analysisResults.execution_time_ms.toFixed(0)}ms
                    </span>
                  </div>

                  {Object.keys(analysisResults.coefficients).length > 0 && (
                    <div>
                      <p className="mb-1 text-xs font-medium text-zinc-500 uppercase tracking-wider">
                        Coefficients
                      </p>
                      {Object.entries(analysisResults.coefficients).map(
                        ([k, v]) => (
                          <div
                            key={k}
                            className="flex justify-between py-0.5 text-xs"
                          >
                            <span>{k}</span>
                            <span className="font-mono font-medium">
                              {v.toFixed(4)}
                            </span>
                          </div>
                        )
                      )}
                    </div>
                  )}

                  {Object.keys(analysisResults.fit_indices).length > 0 && (
                    <div>
                      <p className="mb-1 text-xs font-medium text-zinc-500 uppercase tracking-wider">
                        Fit Indices
                      </p>
                      {Object.entries(analysisResults.fit_indices).map(
                        ([k, v]) => (
                          <div
                            key={k}
                            className="flex justify-between py-0.5 text-xs"
                          >
                            <span>{k}</span>
                            <span className="font-mono">
                              {typeof v === "number" ? v.toFixed(4) : v}
                            </span>
                          </div>
                        )
                      )}
                    </div>
                  )}

                  {analysisResults.error_message && (
                    <p className="rounded-lg bg-red-50 p-3 text-xs text-red-600 dark:bg-red-950/50 dark:text-red-400">
                      {analysisResults.error_message}
                    </p>
                  )}
                </CardContent>
              </Card>
            ) : (
              <div key="empty" className="py-10 text-center text-sm text-zinc-400">
                <p>No results yet.</p>
                <p className="mt-1">
                  Run an analysis from the diagram or type &quot;Analyze this model&quot; in chat.
                </p>
              </div>
            )}
          </AnimatePresence>
        </div>
      )}

      {uiState.activeView === "chat" && <ChatInterface />}
    </aside>
  );
}
