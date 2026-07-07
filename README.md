# Bernorix — Data Analysis Platform

**Upload a dataset. Preview. Run analysis. Get results.**

Bernorix turns CSV/XLS/XLSX data into actionable statistics in seconds. Upload, preview column types and sample rows, run descriptive or SEM analysis, and export APA-formatted tables and reproducible syntax — all math executed natively via numpy/scipy, never by an LLM.

---

## How It Works

1. **Upload** — Drop a CSV, XLS, or XLSX file (up to 25 MB)
2. **Preview** — See column names, inferred types, and preview rows
3. **Run Analysis** — One-click descriptive stats or configure PLS-SEM / CB-SEM
4. **Export** — APA tables, SPSS/Stata/AMOS syntax

## Core Engines

| Engine | Method | 10k rows |
| :--- | :--- | ---: |
| `PLS_SEM_Engine` | Iterative PLS via matrix multiply | ~47 ms |
| `CB_SEM_Engine` | MLE via L-BFGS-B | ~349 ms |
| `SPSS_Descriptive_Engine` | scipy.stats descriptives | ~33 ms |

All math is calculated by numpy/scipy — LLMs never touch a coefficient.

---

## Architecture

```
bernorix-agent/
├── apps/bernorix-api/         # FastAPI backend
│   ├── app/core/
│   │   ├── engines/           # PLS_SEM, CB_SEM, Descriptive
│   │   ├── exporters/         # SPSS, Stata, AMOS
│   │   ├── preprocessing/     # Missing values, Likert, VIF
│   │   ├── reporting/         # APA formatter, interpretation
│   │   ├── schema.py          # Pydantic V2 contracts
│   │   └── sdk.py             # AnalyxCore entry point
│   ├── app/agent/             # Harness: prompts, tools, citation tracker
│   ├── app/services/          # RAG: PDF parser, chunker, vector store
│   └── tests/                 # 112 tests
├── src/ui/                    # Next.js 16 + React Flow frontend
│   └── src/components/
│       ├── diagram/           # VariableNode, dagre layout
│       ├── chat/              # ChatInterface, SuggestionCard
│       ├── integrity/         # IntegrityBadge, IntegrityToggle
│       └── layout/            # 3-panel: sidebar, canvas, right panel
├── docs/
│   ├── specs/SPECS.md         # Full specification
│   ├── plan/mvp_blueprint.md  # Sprint-by-sprint checklist
│   └── validate/              # Risk analysis & harness blueprint
└── packages/                  # analyx-core (future PyPI package)
```

---

## Quick Start

```bash
# Backend
cd apps/bernorix-api
pip install -r requirements.txt
uvicorn app.main:app --reload

# Frontend
cd src/ui
npm install
npm run dev
```

### Cloudflare D1 Job Store

The primary background-job path uses Cloudflare D1 for durable job metadata and Cloudflare R2 for large artifacts.

Required backend environment variables:

```bash
CLOUDFLARE_ACCOUNT_ID=
CLOUDFLARE_D1_DATABASE_ID=
CLOUDFLARE_API_TOKEN=
CLOUDFLARE_D1_API_BASE=https://api.cloudflare.com/client/v4
JOB_STORE_BACKEND=d1
RUN_IN_PROCESS_WORKER=true
JOB_WORKER_CONCURRENCY=2
JOB_POLL_INTERVAL_SECONDS=1
LLM_BACKGROUND_TIMEOUT_SECONDS=240
LLM_INTERACTIVE_TIMEOUT_SECONDS=60
MAX_EXTRACT_CONTEXT_CHARS=120000
LLM_DEFAULT_MODEL=openai-recommended
OPENAI_API_KEY=
OPENAI_DEFAULT_MODEL=gpt-5.5
MOONSHOT_API_KEY=
KIMI_DEFAULT_MODEL=kimi-k2.6
EXTRACT_DIAGRAM_CONTEXT_CHARS=40000
EXTRACT_DIAGRAM_LLM_TIMEOUT_SECONDS=90
EXTRACT_DIAGRAM_MAX_ATTEMPTS=1
```

OpenAI is the default model path. Kimi K2.6 is available as a long-context option through the model selector. Existing background jobs and D1/R2 storage remain unchanged.

Apply the D1 migration before enabling the job endpoints:

```bash
wrangler d1 execute <DATABASE_NAME> --file apps/bernorix-api/migrations/d1/0001_jobs.sql
```

Run the worker as a standalone process when you do not want the FastAPI process to host it:

```bash
cd apps/bernorix-api
python -m app.jobs.worker
```

Local/dev note:

- If D1 credentials are missing in dev/test, tests can use the in-memory fake job store.
- Production should not silently fall back to local SQLite; use `JOB_STORE_BACKEND=sqlite` only if you explicitly choose to add that backend yourself.
- Large job artifacts should live in R2, not D1.

### Dataset Uploads

Use `POST /api/v1/files/upload` for the unified upload flow.

- `PDF` files create paper-ingestion jobs
- `CSV`, `XLS`, and `XLSX` files create dataset records for analysis

The legacy endpoints `POST /api/v1/papers/upload` and `POST /api/v1/datasets/upload` remain available for compatibility.

Supported dataset formats:

- `CSV`
- `XLS`
- `XLSX`

The default upload limit is `25 MB`, configurable with:

```bash
DATASET_MAX_FILE_SIZE_MB=25
```

Storage behavior:

- If R2 is configured, datasets are stored at `datasets/{dataset_id}/{original_filename}` and metadata at `datasets/{dataset_id}/metadata.json`.
- If R2 is not configured, datasets are stored locally at `.bernorix/datasets/{dataset_id}/{original_filename}` with metadata next to the file.

Retrieve dataset metadata later with `GET /api/v1/datasets/{dataset_id}`.

---

## Test Suite

```bash
cd apps/bernorix-api
python -m pytest tests/ -v

# E2E flow (full pipeline validation)
python -m pytest tests/e2e/ -v
```

206 tests — unit, integration, and E2E — all passing.

---

## Deployment

### Docker (local preview)

```bash
docker build -t bernorix-api -f apps/bernorix-api/Dockerfile .
docker run -p 8000:8000 -e OPENAI_API_KEY=sk-... bernorix-api
curl http://localhost:8000/api/v1/health
```

The Dockerfile uses `python:3.12-slim` and layers dependencies before code to cache the `pip install` layer. Pre-built wheels on PyPI mean no C compilation happens during the build — numpy/scipy/PyMuPDF install in seconds.

### Render.com (production)

1. Go to [dashboard.render.com](https://dashboard.render.com) → **New +** → **Web Service**
2. Connect your GitHub repo
3. Fill in:

| Field | Value |
|---|---|
| **Name** | `bernorix-api` |
| **Region** | Singapore |
| **Branch** | `master` |
| **Runtime** | **Docker** (not "Python") |
| **Dockerfile Path** | `apps/bernorix-api/Dockerfile` |
| **Plan** | Free |

4. Add environment variables:

| Key | Value |
|---|---|
| `OPENAI_API_KEY` | `sk-...` |
| `MOONSHOT_API_KEY` | `sk-...` |

5. Click **Deploy**.

Render detects the Dockerfile, builds the image, and runs `uvicorn app.main:app --host 0.0.0.0 --port $PORT --workers 1`. The free tier spins down after 15 min of inactivity (~30 s cold start on first request).

### Frontend (Vercel, recommended)

```bash
cd src/ui
npm install
npm run build
```

Deploy via [vercel.com/new](https://vercel.com/new) — set `NEXT_PUBLIC_API_URL` to your Render API URL.

---

## MarineVC Thesis Alignment

Bernorix directly addresses the **Super Individual Multiplier** thesis:

| Thesis Pillar | Bernorix Implementation |
| :--- | :--- |
| **10x researcher output** | One researcher does the work of a full lab: literature ingestion → path diagram → SEM → APA export, all in one tool |
| **Zero hallucination risk** | LLM generates syntax only; all math executes in pure Python OOP engines with numpy vectorization. No fabricated statistics |
| **Consumer-grade UX** | "Like eating candy" — PDF upload to path diagram in ≤3 clicks, drag-and-drop model building, <3 s analysis execution |
| **Network effects via reproducibility** | Every analysis exports to SPSS/Stata/AMOS syntax, enabling peer validation and departmental adoption |
| **Defensible moat** | Proprietary statistical engines (not wrappers around existing tools) + citation-grounded RAG pipeline + self-correction loop |

### Target Market

- **Primary:** PhD students and early-career researchers in social sciences, marketing, and management (SEM-heavy fields)
- **Secondary:** Market research agencies running PLS-SEM on survey data (CX, employee engagement, brand equity)
- **TAM:** ~2.5M academic researchers globally × $50–100/mo = $150–300M ARR at 10% penetration

### Why Now

1. **LLM reasoning is good enough** to extract structured models from literature — a capability that didn't exist 18 months ago
2. **SPSS/AMOS licenses are expensive** ($1,500+/yr per user) — a pure Python OOP alternative with identical reproducibility is disruptive
3. **AI-native "Super Individuals"** are a rapidly growing demographic (Cursor, Perplexity, Midjourney users) who expect integrated, consumer-grade research tools

---

## License

Proprietary — MarineVC portfolio company.
