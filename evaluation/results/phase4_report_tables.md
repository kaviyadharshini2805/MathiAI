# Phase 1–4 Measured Evaluation Tables & Final Report Audit

> Paste-ready summary generated strictly from saved JSON artifacts under `evaluation/results/`.
> **Do NOT cite provisional `phase3_claim_verifier_smoke.json` metrics** — they were scored against `suggested_label` while `human_label` is `0/133` filled.
> `docs/final_year_project_report.md` has **not** been edited yet.

---

## 1. Paste-Ready Measured Tables (Phases 1–4)

### 1.1 Phase 1 — `all-MiniLM-L6-v2` Retrieval Ablation (`evaluation/results/phase1_metrics.json`)
Dataset: **80 queries** (`60 dev`, `20 test`; `65` in-domain, `15` OOD), 5 warm-up queries, 95% bootstrap CIs (1,000 resamples).

| Config (`ALL` in-domain, `n=65`) | P@1 [95% CI] | P@3 [95% CI] | MRR [95% CI] | Strict Page@1 [95% CI] | Med / p95 ms |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `dense_only` | 50.8% [38.5–61.5%] | 75.4% [64.6–86.2%] | 0.613 [0.502–0.705] | 44.6% [32.3–56.9%] | 16.5 / 19.8 |
| `version_filter_only` | 60.0% [47.7–70.8%] | 76.9% [66.1–86.2%] | 0.669 [0.554–0.769] | 52.3% [40.0–64.6%] | 17.6 / 21.3 |
| `glossary_only` | 67.7% [55.4–78.5%] | 89.2% [81.5–96.9%] | 0.769 [0.682–0.856] | 58.5% [46.2–70.8%] | 15.5 / 19.7 |
| **`full_pipeline`** | **80.0% [69.2–89.2%]** | **89.2% [81.5–96.9%]** | **0.836 [0.749–0.918]** | **69.2% [58.5–80.0%]** | **18.2 / 22.8** |

- **DEV (`n=49`) `full_pipeline`:** P@1 77.6%, P@3 89.8%, MRR 0.823, Strict Page@1 67.3% (17.9 / 23.1 ms).
- **TEST (`n=16`) `full_pipeline`:** P@1 87.5%, P@3 87.5%, MRR 0.875, Strict Page@1 75.0% (18.7 / 21.5 ms).
- **Superseded-version traps (`n=10`):** `dense_only` 40.0% superseded@1 (`glossary_only` 50.0%) → `full_pipeline` **0.0%** superseded@1.

---

### 1.2 Phase 2 — Multilingual Embedder Comparison (`evaluation/results/phase2_retrieval_metrics.json`)
Dataset: `n=63` in-domain (`47 dev`, `16 test`; `Q2_TA` & `Q26_TA` excluded for Phase 4 clause-supersession). `BAAI/bge-m3` skipped (~2.27 GB FP32 vs 8.4 GB RAM / 1.7 GB available, CPU-only).

| Config (`n=63` ALL) | P@1 | P@3 | MRR | Page@1 | Med / p95 ms | `DEV` MRR | `TEST` MRR |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `minilm_no_glossary` | 61.9% | 76.2% | 0.675 | 54.0% | 19.76 / 22.92 | 0.695 | 0.615 |
| `minilm_with_glossary` | 82.5% | 88.9% | 0.849 | 71.4% | 21.08 / 24.43 | 0.840 | 0.875 |
| **`e5_small_no_glossary`** | **92.1%** | **100.0%** | **0.950** | **74.6%** | **30.03 / 34.09** | **0.933** | **1.000** |
| `e5_small_with_glossary` | 93.7% | 98.4% | 0.952 | 71.4% | 31.76 / 35.52 | 0.950 | 0.958 |

**By language (`n=63`):**

| Config | EN (`n=26`) P@1 / P@3 / MRR | TA pure (`n=20`) P@1 / P@3 / MRR | TA-EN (`n=10`) P@1 / P@3 / MRR | HI (`n=5`, small `n`) P@1 / P@3 / MRR |
| :--- | :---: | :---: | :---: | :---: |
| `minilm_no_glossary` | 100.0% / 100.0% / 1.000 | 20.0% / 45.0% / 0.283 | 80.0% / 100.0% / 0.883 | 20.0% / 40.0% / 0.300 |
| `minilm_with_glossary` | 100.0% / 100.0% / 1.000 | 60.0% / 70.0% / 0.633 | 80.0% / 100.0% / 0.883 | 100.0% / 100.0% / 1.000 |
| **`e5_small_no_glossary`** | **100.0% / 100.0% / 1.000** | **80.0% / 100.0% / 0.867** | **100.0% / 100.0% / 1.000** | **80.0% / 100.0% / 0.900** |
| `e5_small_with_glossary` | 100.0% / 100.0% / 1.000 | 80.0% / 95.0% / 0.850 | 100.0% / 100.0% / 1.000 | 100.0% / 100.0% / 1.000 |

- **Peak RSS (cumulative):** MiniLM `591.8 MB`, E5-small `1059.8 MB`.
- **Pre-registered glossary decision (`evaluation/results/phase3_e5_glossary_decision.json`):** DEV MRR 95% CIs overlapped (`no_glossary`: `0.933 [0.876–0.986]` vs `with_glossary`: `0.950 [0.894–1.000]`) → chose **`e5_small_no_glossary`** (`USE_CROSS_LINGUAL_GLOSSARY=False`), confirmed on TEST (`n=16`: MRR `1.000`, P@1 `100.0%`, P@3 `100.0%`, Strict Page@1 `81.25%`).

---

### 1.3 Phase 3 — Clean DEV-Only Abstention Evaluation (`evaluation/results/phase3_abstention_clean.json`)
Thresholds selected via 5-fold stratified CV **strictly inside DEV (`n=79`: 49 in-scope, 30 OOD)**; mean thresholds: `cosine=0.8349`, `reranker=-1.7723`, `combined=(0.8237, -2.8244)`. Evaluated **once on held-out TEST (`n=26`: 16 in-scope, 10 OOD)**.

| Split & Gate | Precision | Recall | F1 | False Abstention Rate |
| :--- | :---: | :---: | :---: | :---: |
| DEV CV `cosine_only` (`n=79`) | 87.1% | 90.0% | **88.5%** | **8.2%** (4/49) |
| DEV CV `keyword_only` (`n=79`) | 100.0% | 3.3% | 6.5% | 0.0% (0/49) |
| DEV CV `reranker_only` (`n=79`) | 81.8% | 90.0% | 85.7% | 12.2% (6/49) |
| DEV CV `combined_cosine_reranker` (`n=79`) | 81.8% | 90.0% | 85.7% | 12.2% (6/49) |
| DEV CV `combined_with_keyword_gate` (`n=79`) | 81.8% | 90.0% | 85.7% | 12.2% (6/49) |
| **TEST `cosine_only` (`n=26`)** | **87.5% [57.1–100.0%]** | **70.0% [37.5–100.0%]** | **77.8% [50.0–95.2%]** | **6.25% (1/16)** |
| TEST `keyword_only` (`n=26`) | 100.0% | 10.0% | 18.2% | 0.0% (0/16) |
| TEST `reranker_only` / `combined*` (`n=26`) | 87.5% | 70.0% | 77.8% | 6.25% (1/16) |
| *Reference only (Phase 2 all-query CV, TEST not held out, `n=105`)* `cosine_only` | 87.2% | 85.0% | 86.1% | 7.7% (5/65) |

- **Recommendation:** **Drop reranker** (no gain on TEST, worse on DEV CV, adds ~60 MB peak RSS + cross-encoder latency).

---

### 1.4 Phase 3 — Passage-Split Claim Dataset & Verifier Infrastructure
- **`evaluation/claims_labeled.csv`:** **133 claims**, strictly split by `(source_doc_number, source_page)` (0 overlap).
  - Splits: `dev=91` (38 supported, 30 unsupported, 23 contradicted); `test=42` (19 supported, 10 unsupported, 13 contradicted).
  - Languages: `en=86` (38/25/23), `ta=35` (13/12/10), `hi=12` (6/3/3).
  - Origins: `changed_number=36`, `paraphrase=34`, `opposite_statement=32`, `extractive_fact=23`, `unsupported_extrapolation=8`.
  - **Human label status:** `0 / 133` filled → **Verifier accuracy metrics pending human annotation** (only provisional `phase3_claim_verifier_smoke.json` exists; NOT cited as results).
- **Separate-process peak RSS (`phase3_claim_verifier_smoke.json`):** `cosine_e5_process=1088.6 MB`, `nli_process=875.3 MB` (`MoritzLaurer/multilingual-MiniLMv2-L6-mnli-xnli`, 428.0 MB safetensors).

---

### 1.5 Phase 4 — Clause-Level Supersession (`evaluation/results/phase4_clause_supersession.json`)
Fixed rule (zero tuned constants) over top-20 candidates using `clause_supersessions` (`relation_type='amended_in_part'`, mapping `G.O. 12` Clauses `3.2` & `3.4` → `G.O. 34` Clauses `3.2(A)` & `3.2(B)`). No existing ChromaDB collection modified.

**Case study — ranks only (not statistics):**

| Model | Query | `G.O. 34 p1` Rank (Before → After) | `G.O. 12 p2` Rank (Before → After) |
| :--- | :--- | :---: | :---: |
| `minilm_full` | `Q2_TA` | **2 → 1** | **1 → 2** *(with `amendment_note`)* |
| `minilm_full` | `Q26_TA` | 3 → 3 | 8 → 8 |
| `e5_small_no_glossary` | `Q2_TA` | **2 → 1** | **1 → 2** *(with `amendment_note`)* |
| `e5_small_no_glossary` | `Q26_TA` | 1 → 1 | 2 → 2 *(with `amendment_note`)* |

**Non-regression — private unaided school query (`G.O. 12` Clause 3.4):**
- `minilm_full`: Clause 3.4 rank **`3 → 11`** (`top5=False`, `top20=True`, `amendment_note=True`).
- `e5_small_no_glossary`: Clause 3.4 rank **`4 → 8`** (`top5=False`, `top20=True`, `amendment_note=True`).

**Full in-domain benchmark before vs after (ALL `n=65`, incl. `Q2_TA` & `Q26_TA`):**

| Model | Pass | P@1 [95% CI] | P@3 [95% CI] | MRR [95% CI] | Strict Page@1 [95% CI] |
| :--- | :--- | :---: | :---: | :---: | :---: |
| `minilm_full` | Before | 80.0% [69.2–89.2%] | 89.2% [81.5–95.4%] | 0.851 [0.763–0.919] | 69.2% [56.9–80.0%] |
| `minilm_full` | **After** | **81.5% [70.8–89.3%]** | **90.8% [83.1–96.9%]** | **0.860 [0.774–0.927]** | **70.8% [58.5–81.5%]** |
| `e5_small_no_glossary` | Before | 90.8% [83.1–96.9%] | 100.0% [100.0–100.0%] | 0.944 [0.895–0.982] | 73.9% [63.1–83.1%] |
| `e5_small_no_glossary` | **After** | **92.3% [84.6–98.5%]** | **100.0% [100.0–100.0%]** | **0.951 [0.900–0.990]** | **73.9% [63.1–84.6%]** |

---

### 1.6 Phase 4 — Eligibility & Security Checks
- **Eligibility edge cases (`data/evaluation/eligibility_edge_cases.json`):** **15/15 (100.0%)** pass after `scripts/fix_phase4_eligibility.py` (`Wetland Holding Limit` `is_mandatory=True`, `PM_KISAN` `Clause 3.1` page `1→2`, `TN_PUDHUMAI_PENN` `clause_reference` → `Section 2 (Benefit Duration)`).
- **Prompt-injection heuristic guard (`evaluation/results/phase4_prompt_guard.json`):**
  - Real corpus chunks false positives: **`0/45` (`0.00%`)**
  - Curated direct malicious examples (`n=18`): **`18/18` (`100.0%`; EN `12/12`, TA `6/6`)**
  - **Held-out-style paraphrased/indirect examples (`n=10`, not retuned):** **`0/10` (`0.0%`; EN `0/6`, TA `0/4`)** — confirms regex guard is strictly a heuristic mitigation, not a formal security boundary.
- **Automated tests:** `28/28` pytest tests passing; `7/7` `backend/tests/test_all_modules.py` suites passing.

---

## 2. Audit of Contradicted / Superseded Claims in `docs/final_year_project_report.md`

| Line(s) | Existing Claim in Report | Contradiction / Required Update |
| :--- | :--- | :--- |
| `L42`, `L212`, `L250` | Only `all-MiniLM-L6-v2` mentioned as encoder | Phase 2–3 added `intfloat/multilingual-e5-small` behind `EMBEDDING_MODEL` (default stays MiniLM until Part C human labels complete; `USE_CROSS_LINGUAL_GLOSSARY=False` recommended for E5). |
| `L46`, `L212` | Only doc-level `{"status": {"$ne": "superseded"}}` filter | Phase 4 Part B added `clause_supersessions` (`amended_in_part`) + deterministic top-20 down-ranking and `amendment_note` on cited chunks. |
| `L48`, `L209` | Glossary expansion always runs | Now gated by `settings.USE_CROSS_LINGUAL_GLOSSARY`; E5 ablation chose `False` under pre-registered overlapping-CI rule. |
| `L51`, `L347` | **Old 6-query pilot results:** P@1 `83.3%`, P@3 `100.0%`, MRR `0.917`, `22.3 ms`, `6/6` eligibility | **Superseded** by Phase 1–4 80→105-query benchmarks with 95% CIs (`full_pipeline` MiniLM `n=65`, E5-small `n=65`, `15/15` eligibility edge cases). |
| `L68` | Only `Q5_TA` cited as cross-lingual gap | Phase 2 measured pure-Tamil (`n=20`) gap directly (`minilm_no_glossary` P@1 `20.0%` vs `e5_small_no_glossary` P@1 `80.0%` / P@3 `100.0%`). |
| `L206` | **`"targeting 450 characters with a 60-character sentence-aligned word overlap"`** | **Code mismatch!** `backend/app/services/ingestion/chunker.py` actually defaults to `target_chunk_size=500`, has an unused `overlap=80` parameter, and keeps the last **10 words (`words[-10:]`)** (or empty string if `< 10` words). |
| `L228–L233` | Only cosine `NLIVerifier` (`0.60`/`0.45`) described | Phase 3 refactored behind `BaseClaimVerifier` with `CosineClaimVerifier` (E5 thresholds `0.84`/`0.78`), `NeuralNLIVerifier` (`multilingual-MiniLMv2-L6-mnli-xnli`), and `HybridClaimVerifier`. Evaluation pending `human_label`. |
| `L237–L238` | Hardcoded `top_score < 0.38` + `OOD_KEYWORDS` | Phase 2/3 made thresholds configurable per embedder (`MiniLM=0.38`, `E5=0.835`) and `use_keyword_gate` toggleable; reranker dropped after clean DEV-only eval. |
| `L275–L310` | Phase 1 `80`-query OOD abstention (`15` OOD: `26.7%`/`40.0%`) as latest result | Superseded by Phase 3 clean DEV-only `105`-query abstention eval (`cosine_only` DEV CV F1 `88.5%`, held-out TEST F1 `77.8%`, FAR `6.25%`). |
| `L311` | `6/6` eligibility accuracy | Expanded in Phase 3/4 to `15/15` clause-grounded edge cases (fixed `EC_12` `is_mandatory=1` bug in Phase 4). |
| `L323` | Security items listed as *"Pending before production"* | **Outdated:** `require_admin_user` fixed in Phase 2; Argon2id hashing, mandatory `SECRET_KEY`, restricted CORS, in-memory single-process rate limiting, and heuristic `PromptInjectionGuard` all implemented in Phase 4. |
| `L327` | *"6 in-domain queries and 2 OOD queries"* | Outdated — dataset is now `105` queries (`65` in-domain, `40` OOD), `133` passage-split claims, and `15` eligibility edge cases. |
| `L328` | Neural NLI listed solely as future work | Already integrated and downloaded (`multilingual-MiniLMv2-L6-mnli-xnli`); awaiting `human_label` annotation and **does not cover Tamil**. |
| `L332` | Mentions root `requirements.txt` cleanup; omits `backend/requirements.txt` | Pinned `backend/requirements.txt` was created in Phase 4; unrelated root files remain untouched pending user approval. |

---

## 3. Honest Remaining Limitations

1. **Demonstration PDF corpus:** All 8 PDFs in `data/documents/` are ReportLab summaries generated by `scripts/generate_official_corpus.py`, not verbatim downloads from `tn.gov.in` / `myscheme.gov.in` / `pmkisan.gov.in`, and lack OCR for scanned circulars.
2. **Tamil NLI coverage gap:** `MoritzLaurer/multilingual-MiniLMv2-L6-mnli-xnli` covers English and Hindi via XNLI, **not Tamil**; claim verification metrics must report Tamil separately once `human_label` is completed.
3. **Small held-out TEST splits:** Retrieval TEST `n=16` in-domain, abstention TEST `n=26` (`16` in-scope / `10` OOD), Hindi `n=5`, claim dataset TEST `n=42` (`4` pages) — bootstrap CIs remain wide.
4. **No live LLM baseline:** No `GEMINI_API_KEY` or `OPENAI_API_KEY` is configured, so baseline-LLM-without-RAG hallucination rate remains `N/A (not measured)` and live generation uses extractive `LocalGroundedProvider`.
5. **Unmodeled eligibility clauses & exemptions:** PM-KISAN Clauses `4(a)` (institutional landholders), `4(b)` (constitutional posts), `4(e)` (professionals), `3.2` (e-KYC), and `4(c)` MTS/Class IV/Group D exemption; `TN_UZHAVAR_PATHUKAPPU` `dryland_acres <= 5.00` limit and Clause `2.3` zero-landholding exemption (when `wetland_acres` is omitted); `TN_PUDHUMAI_PENN` Tamil Nadu ordinary-residence check.
6. **Clause-boundary chunking (future work):** `G.O. (Ms) No. 12` p2 mixes active Clauses `3.1`/`3.3` with amended Clauses `3.2`/`3.4` inside the same chunks, and fixed down-ranking pushes `Clause 3.4` outside top-5 on private-unaided queries (MiniLM `3→11`, E5 `4→8`). Splitting at clause boundaries is **not implemented** and remains future work.
7. **Security hardening limits:** Rate limiter is **in-memory and single-process** (not shared across workers). `PromptInjectionGuard` is strictly a **heuristic mitigation** (`0/10` detection on paraphrased/indirect held-out-style attacks).
8. **Partial Hindi UI/templates & frontend split:** UI strings, abstention templates, and eligibility explanations still fall back to English for Hindi; FastAPI serves the CDN-based SPA (`backend/app/static/index.html`) rather than a built `frontend/` bundle.
9. **Legacy root files:** `src/`, `models/clip-vit-base-patch32/`, `tests/__init__.py`, and root `requirements.txt` remain untouched in the repository root pending cleanup approval.
10. **Part C pending:** Default `EMBEDDING_MODEL` stays `all-MiniLM-L6-v2` and `USE_CROSS_LINGUAL_GLOSSARY=True` until `evaluation/claims_labeled.csv` `human_label` (`0/133`) is filled and evaluated.
