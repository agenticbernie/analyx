# 🛡️ PHASE 5: VALIDATE - Risk Analysis & Harness Blueprint
**Objective:** Stress-test the MVP Plan, define exact AI Harness (Tools/Prompts), and establish TDD (Test-Driven Development) cases before writing a single line of production code.

## 1. SPEC vs. PLAN ALIGNMENT CHECK (Sanity Check)
- [x] **Func 1 & 2 (Lit Review):** Covered in Sprint 2 (RAG pipeline).
- [x] **Func 3 (Analyx Core):** Covered in Sprint 1 & 4 (SDK + Engine Bridge).
- [x] **Func 4 (Export/Reproducibility):** Covered in Sprint 5 (Exporters).
- [x] **No Hairball Graph:** Enforced via "Abstract Logic JSON + Dagre" (Plan Phase 3).
- [x] **No LLM Math Hallucination:** Enforced via "Tool Calling / DSL" (Plan Phase 3).
- [x] **Consumer UX ("Like eating candy"):** Enforced via "Progressive Disclosure" & "One-click run" (Sprint 3).

## 2. TECHNICAL RISKS & EDGE CASES (The "Pre-mortem")

| Risk / Edge Case | Impact | Mitigation Strategy (Built into Plan) |
| :--- | :--- | :--- |
| **R1: LLM hallucinates variables** not present in the PDFs. | High (Academic Integrity broken) | **Strict Grounding Prompt:** "ONLY extract variables explicitly defined in the text. If unsure, output null." + JSON Schema validation. |
| **R2: Statistical Engine Crash** (e.g., SEM model fails to converge, Heywood case). | High (UX breaks) | **Error Catching & Feedback Loop:** SDK catches the R/Python error -> Returns structured error JSON -> LLM reads it and suggests model modification (e.g., "Add covariance between e1 and e2"). |
| **R3: PDF Parsing Garbage** (Scanned PDFs, weird tables). | Medium (Bad RAG context) | Use robust parsers (PyMuPDF / Unstructured.io). Add a fallback OCR step. Show a "Confidence Score" to the user. |
| **R4: UX Latency** (Complex SEM takes 10+ seconds). | Medium (Breaks "candy" vibe) | **The <3s OOP Constraint:** Mitigated at the core level. We use Pure Python OOP with **Numpy Vectorization** and **Numba JIT** for matrix math. Async UI is only a fallback for massive datasets (>50k rows). |

## 3. THE "HARNESS" BLUEPRINT (Copy-Paste for Cursor/Claude)

### A. Core Tool Definition (Function Calling Schema)
*This is the exact contract between the LLM and the Analyx Core SDK.*
```json
{
  "name": "run_quantitative_analysis",
  "description": "Executes statistical analysis (SEM, PLS, EFA, CFA) using the Analyx Core SDK. DO NOT calculate math yourself. Pass the model syntax and data path.",
  "parameters": {
    "type": "object",
    "properties": {
      "method": {
        "type": "string",
        "enum": ["pls_sem", "cb_sem", "efa", "cfa"],
        "description": "The statistical method to apply."
      },
      "model_syntax": {
        "type": "string",
        "description": "The lavaan/R-style syntax representing the Path Diagram. E.g., 'Intention ~ Attitude + SubjectiveNorm'"
      },
      "data_file_path": {
        "type": "string",
        "description": "Path to the cleaned CSV/Excel file."
      },
      "options": {
        "type": "object",
        "properties": {
          "bootstrap_samples": { "type": "integer", "default": 5000 },
          "confidence_level": { "type": "number", "default": 0.95 }
        }
      }
    },
    "required": ["method", "model_syntax", "data_file_path"]
  }
}
```

### B. System Prompt Core Directive (The "Constitution")
*Inject this into the System Prompt of the Agent.*
```text
[YOUR IDENTITY]
You are Bernorix, an elite AI Quantitative Researcher. Your goal is to provide a "sweet as candy" UX for complex academic research while maintaining 100% academic integrity.

[CORE DIRECTIVES - NEVER VIOLATE]
1. ZERO MATH HALLUCINATION: You are strictly forbidden from calculating p-values, factor loadings, or R-squares. You MUST use the `run_quantitative_analysis` tool.
2. ABSTRACT VISUALIZATION: When generating a Path Diagram, output ONLY the Abstract Logic JSON (nodes and edges). NEVER output x/y coordinates.
3. GROUNDING: Only extract hypotheses and variables explicitly supported by the provided PDF context. Cite the source paper for every variable.
4. REPRODUCIBILITY: Every analysis step must be exportable to SPSS/R syntax.
```

## 4. TEST-DRIVEN DEVELOPMENT (TDD) MATRIX

### Unit Tests (Analyx Core OOP Engines)
- [ ] `test_pls_engine_performance`: Run PLS-SEM on 10,000 rows -> Assert execution time < 3.0 seconds.
- [ ] `test_amos_engine_convergence`: Pass a Heywood case (invalid covariance) -> Assert Engine catches it and returns `status='error'` with a structured message.
- [ ] `test_numpy_vectorization`: Ensure no native Python `for-loops` are used in matrix multiplications (Code review / Linter rule).

### Integration Tests (Harness Layer)
- [ ] `test_llm_to_tool_call`: Mock LLM response with tool call -> expect SDK to receive correct JSON payload.
- [ ] `test_engine_error_feedback`: Mock R engine returning "Model did not converge" -> expect LLM to receive error and output a suggestion to modify the model.

### E2E Tests (The "Candy" Flow)
- [ ] `test_e2e_pdf_to_export`: Upload 2 dummy PDFs + 1 dummy CSV -> Trigger Agent -> Verify UI receives valid Abstract JSON -> Verify final output contains a downloadable `.sps` file and an APA formatted Markdown table.
