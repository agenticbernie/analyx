# 📋 PHASE 4: PLAN - Bernorix Agent MVP Blueprint
**Target:** MVP Delivery (14 Days / 5 Sprints)
**Dev Mode:** AI-Assisted (Cursor/Claude) + Super Individual Workflow
**Core Loop:** Ingest PDFs → Extract Abstract JSON → Render Path Diagram → Harness Analyx Core → Export Reproducible Scripts + APA Tables

## 📁 REPO STRUCTURE (Proposed)
```
bernorix-agent/
├── packages/
│   └── analyx-core/        # PyPI Package: The Pure Python OOP Math Engine
│       ├── analyx_core/
│       │   ├── engines/    # OOP Classes (pls_engine.py, amos_engine.py, spss_engine.py)
│       │   ├── schema.py   # Pydantic models
│       │   └── sdk.py      # Main entry point & router
│       └── tests/
├── apps/
│   └── bernorix-api/       # FastAPI Backend (Harness & Agent Logic)
│       ├── app/
│       │   ├── routers/
│       │   └── main.py
├── src/ui/                 # Next.js + React Flow (Frontend)
└── docs/                   # Specs, Plan, Validate
```

## 📝 STEP-BY-STEP IMPLEMENTATION CHECKLIST

### 🔹 Sprint 1: The Pure Python OOP Math Engine (Days 1-3)
- [ ] Initialize Python Monorepo (Poetry for `analyx-core`, Pip/FastAPI for `bernorix-api`).
- [ ] Define Pydantic V2 schemas (`AnalysisRequest`, `AnalysisResult`, `PathDiagram`).
- [ ] **Build OOP Engine Classes:** Implement `PLS_SEM_Engine` (iterative algorithm via Numpy), `CB_SEM_Engine` (MLE via Scipy.optimize), and `SPSS_Descriptive_Engine`.
- [ ] **Performance Tuning:** Apply Numpy vectorization. Add `@numba.jit` decorators for heavy matrix operations to guarantee the <3s constraint.
- ✅ *Success Criteria:* `pytest` passes. Benchmark script confirms PLS-SEM and CB-SEM execute in < 3.0 seconds on a 1000x20 dummy dataset.

### 🔹 Sprint 2: Harness & Agent Logic (Days 3-5)
- [ ] Implement RAG pipeline for PDF ingestion (chunking, embedding, citation tracking)
- [ ] Design System Prompt v1: Extract Abstract Logic JSON (no x/y coordinates, strict schema)
- [ ] Implement Function Calling Tools: `run_sem()`, `run_efa()`, `generate_questionnaire()`, `export_to_spss()`
- [ ] Build self-correction loop: If SDK returns error, AI retries with corrected syntax (max 2 loops)
- ✅ *Success Criteria:* Agent can ingest 3 sample papers → output valid `Abstract JSON` → call mock `run_sem()` successfully.

### 🔹 Sprint 3: Frontend & Path Diagram UI (Days 6-8)
- [ ] Setup React + Next.js + React Flow + `dagre` auto-layout engine
- [ ] Build drag-and-drop canvas: Add/Remove variables, connect edges, edit hypothesis labels
- [ ] Sync UI state with Backend via REST/WebSocket (real-time JSON updates)
- [ ] Add "Like eating candy" UX: One-click run, progress skeletons, contextual tooltips
- ✅ *Success Criteria:* User can drag variables, modify edges, and frontend auto-calculates clean layout without overlap.

### 🔹 Sprint 4: FastAPI Integration & Syntax Exporters (Days 9-11)
- [ ] Connect FastAPI endpoints to the `Analyx Core` SDK (Instantiate OOP classes based on `method` parameter).
- [ ] Implement Data Preprocessing pipeline (Missing values, Likert detection) before feeding into the OOP Engines.
- [ ] **Build Syntax Exporters:** Create modules to translate the `AnalysisResult` and AST back into valid `.sps` (SPSS), `.do` (Stata), and `.amw` (AMOS) syntax strings for academic reproducibility.
- ✅ *Success Criteria:* API receives JSON -> Routes to OOP Engine -> Returns math results in <3s -> Generates valid SPSS syntax string for download.

### 🔹 Sprint 5: Export, Reproducibility & Polish (Days 12-14)
- [ ] Build exporters: `.sps` (SPSS), `.do` (Stata), R script, AMOS-compatible XML
- [ ] Implement APA/IEEE table generator (Markdown → PDF/Word)
- [ ] Add "Research Integrity Mode": Clear citation mapping, AI-synthesis vs. original data distinction
- [ ] Final E2E testing, bug squash, README update, demo video script
- ✅ *Success Criteria:* One-click export produces runnable scripts. Output matches manual SPSS/AMOS results within ±0.001 tolerance.

## ⚙️ AI CODING ASSISTANT GUIDELINES (For Cursor/Claude)
1. **Context Isolation:** Never paste entire repo into prompt. Work per module (`/src/core`, `/src/agent`, etc.).
2. **Schema-First Development:** Always generate/update JSON Schema before writing logic. Validate with `ajv`/`pydantic`.
3. **Test-Driven Harness:** Every new tool/function must have a mock test before implementation.
4. **No Math in LLM:** Enforce `@rule: LLM generates syntax only. Analyx Core executes math. Violation = prompt rewrite.`
5. **Progressive Disclosure UI:** Hide complexity. Default to "Sweet Flow". Advanced settings behind `/settings` or `?debug=true`.

## 🎯 MVP SCOPE BOUNDARIES
- ✅ **IN:** PDF RAG, Abstract Path Diagram, Analyx Core SEM-PLS/FA, Export to SPSS/R, APA formatting
- ❌ **OUT:** Native Knowledge Graph, Custom statistical algorithms from scratch, Payment/Crypto integration, Auto-thesis writing
