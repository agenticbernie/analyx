# 📝 PROJECT SPECIFICATION: Bernorix Agent (v1.0)
**Status:** SPEC Phase (Awaiting Approval)
**Project Lead:** Bernie (Super Individual / HackOn Team)
**Target Investor Thesis:** MarineVC (AI-Native / Super Individual Multiplier)
**Core Philosophy:** Consumer-first UX ("Like eating candy") for complex quantitative research.

## 1. Executive Summary
Bernorix Agent is an AI-native consumer application designed to multiply the productivity of "Super Individuals" in academic and market research. Unlike traditional search engines (e.g., Perplexity) that only synthesize qualitative text, Bernorix Agent bridges the gap between literature review and quantitative execution. By leveraging a proprietary **Analyx Core SDK** via Harness Engineering, it allows a single researcher to perform complex statistical analyses (PLS-SEM, SPSS, AMOS) with a frictionless, "sweet as candy" UX, ensuring 100% academic integrity and reproducibility.

## 2. Core User Stories

### Epic 1: Literature Review & Fact-Checking (Func 1 & 2)
- **US 1.1:** As a researcher, I want to upload multiple PDF papers so that the Agent can fact-check their claims against established academic consensus and rate their credibility.
- **US 1.2:** As a researcher, I want the Agent to automatically discover and cite trusted media/academic sources (prioritizing VN, US, UK) so that I can build a robust Literature Review without manual searching.
- **US 1.3:** As a researcher, I want the Agent to identify Research Gaps from the ingested papers so that I can formulate novel Hypotheses.

### Epic 2: Dynamic Path Diagram (The Visual Interface)
- **US 2.1:** As a researcher, I want the Agent to automatically generate a Conceptual Framework (Path Diagram) based on the literature so that I can visually see the relationships between Independent, Mediating, and Dependent variables.
- **US 2.2:** As a researcher, I want to drag-and-drop nodes and edges on the Path Diagram to manually adjust hypotheses (e.g., adding a new variable) so that I have full control over my research model.

### Epic 3: Quantitative Execution via Analyx Core (Func 3)
- **US 3.1:** As a researcher, I want to upload raw survey data (e.g., Excel/CSV) so that the Agent automatically detects variable types and recommends the appropriate statistical methods (e.g., Cronbach's Alpha, EFA, CFA, SEM-PLS).
- **US 3.2:** As a researcher, I want the Agent to use the Analyx Core SDK to execute the statistical analysis via Harness Engineering (calling R/Python/SPSS engines) so that the math is 100% accurate and free from LLM hallucinations.
- **US 3.3:** As a researcher, I want the Agent to automatically build a standardized questionnaire (Likert scale) based on the Path Diagram variables so that I can immediately start collecting data.

### Epic 4: Reproducibility & Export (Func 4)
- **US 4.1:** As a researcher, I want the Agent to export the exact analysis workflow (including data transformations and syntax) into standard formats (SPSS `.sps`, AMOS `.amw`, R scripts) so that my research is 100% reproducible and academically rigorous.
- **US 4.2:** As a researcher, I want the final output (tables, charts, interpretations) to be formatted in strict APA/IEEE standards so that I can directly paste it into my thesis/paper.

## 3. Acceptance Criteria (Key Constraints)
- **AC 1 (Zero Math Hallucination & Pure Execution):** The LLM is strictly forbidden from calculating math. All math MUST be executed by the `Analyx Core` PyPI package.
- **AC 2 (The <3 Seconds Rule):** The `Analyx Core` OOP Engine MUST execute complex models (PLS-SEM, CB-SEM) in **under 3 seconds** for datasets up to 10,000 rows, utilizing Numpy vectorization and Numba JIT.
- **AC 3 (No Hairball Graph):** The visual graph feature MUST be a Conceptual Path Diagram (max 10-15 nodes) using Abstract Logic JSON + Auto-layout (Dagre), NOT an Obsidian-style Knowledge Graph.
- **AC 4 (Consumer UX):** The entire workflow from PDF upload to Path Diagram generation must take less than 3 clicks/interactions.

## 4. Scope Adjustments (The OOP Pivot)
- ✅ **IN SCOPE (NEW):** Developing proprietary statistical algorithms from scratch in Pure Python OOP (re-implementing formulas from the legacy `math` package into dedicated Engine Classes like `PLS_SEM_Engine`, `CB_SEM_Engine`).
- ❌ **OUT OF SCOPE:** Bridging to external proprietary software (SPSS/AMOS) via subprocess/CLI for *execution*. (We only *export syntax* to them for reproducibility, execution is 100% native Python).

## 5. Next Steps (RIPER-5 Workflow)
- [ ] **Bernie's Review:** Review this SPEC document. Adjust any User Stories or Acceptance Criteria.
- [ ] **Approve:** Reply with `go` or `ENTER INNOVATE MODE` to proceed to the INNOVATE phase (where we will explore 2-3 architectural approaches for the Analyx Core SDK and Path Diagram JSON schema).
