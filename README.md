# ResearchPilot

**ResearchPilot** is an evidence-grounded research ideation assistant (Proof-of-Concept Creative Support Tool) for Computer Science, AI, and Machine Learning students and early-stage researchers.

> *"ResearchPilot is an evidence-grounded research ideation assistant that helps researchers move from a broad topic to multiple testable research directions through literature exploration, full-text analysis, prior-art checking, and experiment planning."*

> **For UI redesign / team handover**, see **[docs/PROJECT_GUIDE.md](docs/PROJECT_GUIDE.md)** (Chinese developer handover guide covering completed features, architecture boundaries, 21 REST/SSE endpoints, and local dev workflow).

---

## Core Value Loop: Explore → Diversify → Validate

1. **Explore (Stage 1–2 — Living Research Tree)**: Searches real literature via **OpenAlex**, **arXiv** (zero-key built-in), and optional **Semantic Scholar**, ranks abstracts via lightweight ONNX embeddings (**FastEmbed** `all-MiniLM-L6-v2` + **FAISS CPU** / NumPy fallback), and grows an interactive dynamic-$N$ **Living Research Tree** of sub-directions (hover branches for summaries and representative papers, click to enter deep reading).
2. **Acquire Evidence (Stage 3)**: Fetches full-text PDFs **only for the 2–4 key papers** of the selected direction (`arXiv PDF → OpenAlex OA PDF → S2 OA PDF → OpenAlex Content API`). When automatic download fails, a per-paper drag-and-drop `Upload PDF for deeper analysis` zone accepts university library PDFs (streaming up to 25 MB, parsed strictly in memory) while allowing non-blocking abstract-level continuation.
3. **Diversify & Validate (Stage 4–5)**: Extracts grounded per-paper & cross-paper insights (`direct_fulltext`, `mixed_fulltext_and_abstract`, or `section_rag_fallback`), generates 4 orthogonal ideas (`Method Innovation`, `Robustness`, `Efficiency`, `Cross-Domain`) using DeepSeek reasoning (`reasoning_effort="max"` on deep thinking stages) with live **SSE thinking & phase streaming**, runs secondary **Prior-Art Collision Checks** (never claiming `"Novel: YES"`), verifies public code repositories, and produces an actionable **Research Plan** with baselines, datasets, metrics, ablations, a checkable **Smoke Test**, and redacted `.md` / `.json` exports.

---

## User-Defined Research Idea Assessment

Users can now submit their own research questions, specify research constraints and receive feedback based on relevant literature. The system preserves the original research idea while providing questions, optional suggestions and evidence-based comparisons. Users can freely revise their ideas and request further feedback.

This feature was introduced in response to user evaluation findings to better support user autonomy.

Select Review my own idea on the home screen to access this feature. Cached Demo Mode provides a recorded example, while Live Mode supports the assessment of new research ideas.

### Planning from a confirmed draft

In Live mode, confirm a draft in Stage 4 and choose whether to generate a plan. **Check prior art before planning** is off by default. Enabling it sends the title and question (up to 300 characters per query) to literature search providers. The model receives the idea including constraints and shortlisted abstracts for comparison. The check can add latency and model usage. If you skip it, the plan still uses your confirmed idea and the selected evidence.

Both planning endpoints accept the optional boolean `check_prior_art`. A saved plan is reused without another search. The Stage 5 view and Markdown export show the comparison when requested. An unknown overlap does not establish novelty. The home-page reviewer remains separate.

See the [Implementation section](docs/member-b/report.tex) and [architecture diagram](docs/member-b/architecture.pdf).

## Quick Start

### 1. Backend Setup (Python 3.12+)

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### 2. Frontend Setup (Node.js 20+)

```powershell
cd frontend
npm install
npm run build   # produces frontend/dist/ for single-port serving, OR use `npm run dev` on :5173
```

### 3. Run Locally

**Single-port mode** (FastAPI serves built `frontend/dist` on port `8000`):

```powershell
.\.venv\Scripts\python.exe -m uvicorn api.server:app --host 127.0.0.1 --port 8000
```

**UI development mode** (hot-reload on `http://localhost:5173` proxied to `:8000`):

```powershell
# Terminal 1
.\.venv\Scripts\python.exe -m uvicorn api.server:app --reload --host 127.0.0.1 --port 8000

# Terminal 2
cd frontend && npm run dev
```

Without any API keys configured, ResearchPilot boots in **Cached Demo Mode** using `examples/demo_topic.json` (`"Retrieval-Augmented Generation"` → `"Adaptive Retrieval"`).

### 4. Enable Server-Side Live Mode (Optional)

Copy `.env.example` to `.env` (gitignored) and set your server-side LLM key:

```ini
LLM_API_KEY=your_deepseek_or_openai_compatible_key
LLM_PROVIDER=deepseek
LLM_BASE_URL=https://api.deepseek.com
LLM_MODEL=deepseek-flash

# Optional retrieval defaults (end-users can also supply session-memory source keys via UI)
OPENALEX_API_KEY=
OPENALEX_EMAIL=
SEMANTIC_SCHOLAR_API_KEY=
GITHUB_TOKEN=
```

*(Note: End-users never enter LLM keys in the browser. Session-only retrieval keys for OpenAlex, Semantic Scholar, and GitHub can optionally be set per browser session via the `Source Keys` modal; arXiv works without any key.)*

---

## Repository Structure

```text
ResearchPilot/
├── api/                     # FastAPI REST + 4 SSE /stream routes, SessionStore, streaming upload
├── frontend/                # Vite + React 19 + TypeScript + Tailwind CSS UI (ready for redesign)
├── models/schemas.py        # Locked enums, constants, and 27 Pydantic v2 data contracts
├── services/                # Pure-Python retrieval, RAG, PyMuPDF, DeepSeek streaming, prior-art, export
├── prompts/                 # 8 prompt templates
├── examples/demo_topic.json # Complete offline SessionBundle golden fixture
├── tests/                   # Offline tests (schemas, search, PDF, RAG, pipeline, API, SSE, loopholes)
├── docs/                    # PROJECT_GUIDE.md (UI handover), PRD.md, TECH_DESIGN.md, SPEC.md
├── .env.example             # Server environment template
└── requirements.txt
```

---

## Running Offline Tests

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```

## Development Milestones

- **Project Proposal:** Defined the research ideation problem, project objectives and initial system design.
- **Prototype Development:** Implemented literature retrieval, evidence grounding, research idea generation and experimental planning.
- **Demo and Feedback:** Demonstrated the prototype and identified areas for improvement based on TA feedback.
- **Evidence checks and draft feedback:** We reviewed a cached Adaptive Retrieval proposal (Case A) and ran one live assessment of a constructed draft against one preselected summary (Case B). See the [assessment module and records](evaluation/idea_assessment/README.md) for reproduction instructions and limitations. Seven additional offline tests cover draft preservation and evidence handling.
- **User Evaluation:** Conducted a comparative user study with DeepSeek V4 Flash and analyzed creativity support, research idea development and user autonomy.
- **System Refinement:** Refined the interaction workflow to better support user-defined research ideas.
- **Final Integration:** Integrated the system, evaluation materials, documentation and final report.

## Task Allocation among Group Members

| Member | Main Contributions |
| --- | --- |
| Dixin Deng | UI design and refinement, development of a standalone research idea assessment module, prompt engineering, prior-art and evidence verification, automated testing, literature review, case study design and analysis, and report writing. |
| Yue Dai | Frontend code modifications and UI maintenance, user study design, questionnaire development, data analysis, visualization, evaluation documentation, README maintenance and report writing.|
| Sharon Huang | |
| Yufan Xu | Initial ResearchPilot MVP (FastAPI, SSE progress, retrieval configuration and React interface), integration of the draft review module, optional prior-art checks for user-defined plans, export and regression tests, architecture diagram and Implementation section. |

Yufan Xu used ChatGPT and Codex to assist with code review, integration, implementation, test design, the architecture diagram and drafting the Implementation section.

Dixin Deng used Codex to help implement the standalone assessment module and its tests.

All group members contributed to project discussions, system refinement and final report preparation. The development history is documented in the Git commit history.

