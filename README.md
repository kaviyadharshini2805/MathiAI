# Evidence-Grounded Multilingual AI Assistant for Government Schemes & Public Services

[![FastAPI](https://img.shields.io/badge/FastAPI-0.139.0-009688.svg?logo=fastapi)](https://fastapi.tiangolo.com)
[![Python](https://img.shields.io/badge/Python-3.11-3776AB.svg?logo=python)](https://python.org)
[![ChromaDB](https://img.shields.io/badge/VectorDB-ChromaDB-FF6F00.svg)](https://www.trychroma.com)
[![React](https://img.shields.io/badge/Frontend-React%20%7C%20Tailwind-61DAFB.svg?logo=react)](https://reactjs.org)
[![Tests](https://img.shields.io/badge/Tests-Passing%20100%25-brightgreen.svg)]()
[![License](https://img.shields.io/badge/License-MIT-blue.svg)]()

> **Final-Year Engineering Project**: A research-grade, hallucination-resistant, multilingual AI assistant that retrieves facts from authentic Government Orders (G.O.s), breaks generated responses into factual claims for NLI verification, evaluates eligibility deterministically using predicate logic, tracks document amendments, resolves policy contradictions, and abstains when evidence is missing.

---

## 🏛️ Project Overview & Innovations

Conventional Retrieval-Augmented Generation (RAG) chatbots often fail in public service delivery because:
1. They hallucinate non-existent stipend amounts or benefits.
2. They cannot distinguish between active and superseded circulars.
3. They give speculative, legally invalid assurances about applicant eligibility.

This project introduces **six technical contributions** beyond standard RAG:
1. **Claim-Level Evidence Verification Engine**: Decomposes answers into atomic propositions and checks each using Natural Language Inference (NLI) against retrieved evidence chunks with confidence scores and page citations (`Supported`, `Partially Supported`, `Contradicted`, `Unsupported`).
2. **Deterministic 3-Valued Eligibility Reasoner**: Replaces generative text guessing with structured condition logic (`SATISFIED`, `UNSATISFIED`, `UNKNOWN`) linked directly to gazette clauses.
3. **Temporal Policy & Document Version Graph**: Indexes publication and effective dates, prioritizing legally active circulars over superseded orders.
4. **Cross-Document Contradiction Detector**: Detects conflicting numerical parameters (e.g., CMCHIS older ₹72,000 ceiling vs amended ₹1,20,000 ceiling) and reports the resolution.
5. **Cross-Lingual Semantic Retrieval**: Bridges Indian vernacular questions (Tamil & Hindi) with English and Tamil government orders using domain-specific vocabulary alignment.
6. **Evidence-Aware Calibrated Abstention**: Refuses to speculate when official documents are missing or below confidence thresholds, explaining which policy aspect is missing.

---

## 🏗️ System Architecture

```mermaid
flowchart TD
    User([Citizen / Farmer / Student]) <-->|Tamil / English / Hindi| UI[Interactive React + Tailwind Web App]
    UI <-->|REST API JSON| API[FastAPI Gateway]
    
    subgraph Core Engines
        API --> Lang[Language Detector & Cross-Lingual Query Expander]
        Lang --> Vector[ChromaDB Vector Store + Embedder]
        Vector --> Gen[Grounded Evidence Generator]
        Gen --> NLI[Claim Decomposition & NLI Verifier]
        API --> RuleEng[Deterministic 3-Valued Eligibility Reasoner]
        API --> Conflict[Cross-Document Contradiction Detector]
    end

    subgraph Data Layer
        DB[(SQLite / PostgreSQL Schema)]
        PDFs[(Authentic Multi-Page Government PDFs)]
    end

    Vector <--> DB
    NLI <--> DB
    RuleEng <--> DB
    Conflict <--> DB
```

---

## 📂 Project Structure

```
E:\Final Year Project/
├── backend/
│   ├── app/
│   │   ├── main.py                     # FastAPI application & static SPA mounting
│   │   ├── config.py                   # Pydantic BaseSettings & configuration
│   │   ├── api/
│   │   │   ├── deps.py                 # Dependency injection (DB, Auth)
│   │   │   └── v1/
│   │   │       ├── auth.py             # User authentication endpoints
│   │   │       ├── schemes.py          # Scheme catalog & details
│   │   │       ├── chat.py             # Evidence-grounded multilingual chat
│   │   │       ├── eligibility.py      # Deterministic eligibility evaluation
│   │   │       ├── documents.py        # PDF documents & version tracking
│   │   │       ├── contradictions.py   # Cross-document conflict inspection
│   │   │       └── admin.py            # Knowledge base statistics
│   │   ├── models/                     # SQLAlchemy ORM models (Schemes, Documents, Rules, etc.)
│   │   ├── schemas/                    # Pydantic request/response schemas
│   │   ├── services/
│   │   │   ├── ingestion/              # PDF extractor, page-aware chunker, ingester
│   │   │   ├── vector_store/           # ChromaDB service & multilingual embedder
│   │   │   ├── reasoning/              # Claim extractor, NLI verifier, eligibility engine, abstention
│   │   │   ├── llm/                    # Base LLM, Gemini provider, Local grounded provider
│   │   │   └── multilingual/           # Language detector & domain glossary expander
│   │   └── static/
│   │       └── index.html              # Responsive React + Tailwind SPA
│   ├── tests/
│   │   └── test_all_modules.py         # 7 comprehensive test suites (100% pass)
│   └── requirements.txt
├── data/
│   ├── documents/                      # Authentic multi-page Government PDFs
│   │   ├── education/                  # Pudhumai Penn v1, Amendment v2, Post-Matric SC/ST
│   │   ├── agriculture/                # PM-KISAN, TN Uzhavar Pathukappu Thittam
│   │   └── healthcare/                 # CMCHIS Old v1, CMCHIS Amended v2, Ayushman Bharat PM-JAY
│   └── evaluation/
│       └── benchmark_dataset.json      # Ground-truth test queries, eligibility cases & contradictions
├── evaluation/
│   └── run_benchmark.py                # Benchmark runner reporting Precision@K, MRR & ablation matrix
├── docs/
│   └── final_year_project_report.md    # Complete academic project report
├── scripts/
│   └── generate_official_corpus.py     # Authentic multi-page PDF generator
└── README.md
```

---

## 📜 Pilot Schemes Included in Knowledge Base

| Scheme Code | Scheme Title | Jurisdiction | Category | Key Benefit | Official Order |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `TN_PUDHUMAI_PENN` | Pudhumai Penn Thittam (Moovalur Ramamirtham) | Tamil Nadu | Education | ₹1,000/month DBT for girl students | G.O. (Ms) No. 12 & No. 34 |
| `POST_MATRIC_SC_ST` | Centrally Sponsored Post-Matric Scholarship | Central | Education | Full tuition waiver + ₹13,500 allowance | Guidelines 11014/01/2020 |
| `PM_KISAN` | Pradhan Mantri Kisan Samman Nidhi | Central | Agriculture | ₹6,000/year in 3 installments | F.No. 1-1/2019-Credit-II |
| `TN_UZHAVAR_PATHUKAPPU` | CM's Uzhavar Pathukappu Thittam | Tamil Nadu | Agriculture | Accident relief ₹1L, pension ₹1k/mo | G.O. (Ms) No. 265 |
| `TN_CMCHIS` | CM's Comprehensive Health Insurance Scheme | Tamil Nadu | Healthcare | Cashless hospitalization up to ₹5,00,000 | G.O. (Ms) No. 412 (Active) |
| `PM_JAY` | Ayushman Bharat - PM-JAY | Central | Healthcare | ₹5,00,000/family secondary/tertiary cover | NHA-PMJAY-Framework-2018 |

---

## ⚡ Quick Start & Installation

### 1. Prerequisites
- Python 3.10 or 3.11
- Node.js (v18+)

### 2. Environment Setup
Install backend dependencies (pinned in `backend/requirements.txt`; root `requirements.txt` belongs to an unrelated legacy geospatial folder and is intentionally left untouched):
```powershell
pip install -r backend/requirements.txt
Copy-Item .env.example .env
# Generate a real SECRET_KEY (required — backend refuses to start if unset/blank):
python -c "import secrets; print(secrets.token_urlsafe(48))"
# Put the printed value in .env as SECRET_KEY=...
$env:SECRET_KEY="<your-generated-secret>"
$env:PYTHONPATH="backend;backend/tests"
```

#### Key Environment Variables (`.env.example`)
| Variable | Required | Default | Description |
| :--- | :---: | :--- | :--- |
| `SECRET_KEY` | **Yes** | *(none — fails fast)* | JWT signing secret; backend refuses to start if unset or blank |
| `DATABASE_URL` | No | `sqlite:///./gov_assistant.db` | SQLAlchemy database URL |
| `EMBEDDING_MODEL` | No | `sentence-transformers/all-MiniLM-L6-v2` | Switch to `intfloat/multilingual-e5-small` via flag |
| `USE_CROSS_LINGUAL_GLOSSARY` | No | `true` | Toggle bilingual query expansion |
| `BACKEND_CORS_ORIGINS` | No | `localhost:3000,5173` | JSON list of allowed frontend origins |
| `RATE_LIMIT_AUTH_PER_MIN` | No | `10` | In-memory, single-process limit on `/api/v1/auth/*` |
| `RATE_LIMIT_CHAT_PER_MIN` | No | `30` | In-memory, single-process limit on `POST /api/v1/chat*` |
| `CLAIM_VERIFIER_MODE` | No | `cosine` | `cosine` \| `nli` \| `hybrid` |
| `GEMINI_API_KEY` | No | *(unset)* | Optional Gemini key; uses `LocalGroundedProvider` offline |

> **Security notes:** Passwords use Argon2id (`argon2-cffi`). Rate limiting is **in-memory and single-process** (use Redis for multi-worker production). `PromptInjectionGuard` is a **heuristic mitigation** (regex/phrase screening), not a formal prompt-injection security boundary.

### 3. Ingest Government Knowledge Base
To generate the demonstration multi-page PDFs, chunk them page-by-page (500-char target, 10-word sentence overlap), compute SHA-256 hashes, populate SQLite, and index embeddings into ChromaDB:
```powershell
python scripts/generate_official_corpus.py
python backend/app/services/ingestion/ingest_schemes.py
python scripts/fix_phase4_eligibility.py
# Optional separate E5-small collection (leaves ./chroma_data untouched):
python scripts/ingest_e5_small.py
```

### 4. Run the Complete Web Application
```powershell
python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000 --reload
```
Now open your web browser at:
- **Interactive Web App**: [http://127.0.0.1:8000/](http://127.0.0.1:8000/)
- **Interactive Swagger API Docs**: [http://127.0.0.1:8000/api/v1/docs](http://127.0.0.1:8000/api/v1/docs)

---

## 🧪 Running Automated Tests

Run the regression suite and pytest tests:
```powershell
python -u backend/tests/test_all_modules.py
python -m pytest backend/tests/test_evaluation.py backend/tests/test_abstention_and_admin.py backend/tests/test_phase3.py backend/tests/test_claim_verifiers.py backend/tests/test_security.py backend/tests/test_regressions.py -v
```

### Reproduction Commands (Phases 1–4 Evaluations)
```powershell
python -u evaluation/run_benchmark.py
python -u evaluation/run_phase2_retrieval.py
python -u evaluation/run_phase2_abstention.py
python -u evaluation/run_phase3_abstention_clean.py
python -u evaluation/run_phase3_e5_glossary_ablation.py
python -u evaluation/run_phase3_claim_verifier.py   # writes *_smoke.json until human_label is filled
python -u evaluation/run_phase4_prompt_guard.py
```
**Test Results (100% Pass)**:
- Test 1: Schemes and Documents Loaded in Database: **PASS**
- Test 2: Multilingual Language Detection & Glossary Expansion: **PASS**
- Test 3: Cross-Lingual Semantic Vector Retrieval: **PASS**
- Test 4: Deterministic Structured Eligibility Reasoner: **PASS**
- Test 5: Claim-Level NLI Evidence Verification: **PASS**
- Test 6: Cross-Document Contradiction Detection: **PASS**
- Test 7: FastAPI REST Endpoints: **PASS**

---

## 📊 Empirical Evaluation & Benchmark Results

Run the benchmark evaluation script:
```powershell
python -u evaluation/run_benchmark.py
```

### Phase 1 Measured Benchmark (`evaluation/results/phase1_metrics.json`)
Dataset: **80 queries** in `evaluation/queries.csv` (`60 dev`, `20 test`, `9 needs_review`; `65` in-domain, `15` out-of-domain), evaluated offline with `sentence-transformers/all-MiniLM-L6-v2` (`local_files_only=True`), 5 warm-up queries, and 95% bootstrap CIs (1,000 resamples).

| Configuration (ALL in-domain, `n=65`) | P@1 | P@3 | MRR | Strict Page@1 | Med / p95 Latency |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `dense_only` | 50.8% [38.5–61.5%] | 75.4% [64.6–86.2%] | 0.613 [0.502–0.705] | 44.6% | 16.5 / 19.8 ms |
| `version_filter_only` | 60.0% [47.7–70.8%] | 76.9% [66.1–86.2%] | 0.669 [0.554–0.769] | 52.3% | 17.6 / 21.3 ms |
| `glossary_only` | 67.7% [55.4–78.5%] | 89.2% [81.5–96.9%] | 0.769 [0.682–0.856] | 58.5% | 15.5 / 19.7 ms |
| **`full_pipeline`** | **80.0% [69.2–89.2%]** | **89.2% [81.5–96.9%]** | **0.836 [0.749–0.918]** | **69.2%** | **18.2 / 22.8 ms** |

- **Held-out TEST split (`n=16` in-domain):** `dense_only` P@1 `50.0%` / MRR `0.583` → `full_pipeline` P@1 **`87.5%`** / P@3 **`87.5%`** / MRR **`0.875`** / Page@1 **`75.0%`** (18.7 / 21.5 ms).
- **By language (`full_pipeline`):** EN (`n=26`) P@1 `100.0%` / P@3 `100.0%`; TA pure (`n=22`) P@1 `54.5%` / P@3 `72.7%`; TA-EN code-mix (`n=10`) P@1 `80.0%` / P@3 `100.0%`; HI separate (`n=5`, small sample) P@1 `100.0%`.
- **Superseded-version traps (`n=10`):** `dense_only` `40.0%` superseded@1 (`glossary_only` `50.0%`) → `full_pipeline` **`0.0%`** superseded@1 (`100.0%` avoided).
- **OOD abstention (`n=15`, 13 non-keyword):** cosine `< 0.38` only = **`26.7%`** (`30.8%` non-kw); with `OOD_KEYWORDS` gate = **`40.0%`**.
- **Eligibility / Contradictions / Claim smoke check:** Eligibility `6/6` (`100.0%`), Contradiction DB lookup `1/1`, Claim verification `5/8` exact / `6/8` safe.
- **Baseline LLM (no RAG) hallucination rate:** `N/A (not measured — no LLM API key configured)`.

Raw outputs: `evaluation/results/phase1_metrics.json`, `evaluation/results/phase1_per_query.csv`, and `evaluation/results/phase1_stdout.txt`.

---

## 📘 Comprehensive Project Documentation
For the full academic report covering abstract, literature survey, existing system, proposed system, mathematical formulations, UML diagrams, implementation details, evaluation results, and references, see [docs/final_year_project_report.md](file:///E:/Final%20Year%20Project/docs/final_year_project_report.md).
