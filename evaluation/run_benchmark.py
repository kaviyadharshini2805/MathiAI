import csv
import io
import json
import os
import sys
import time
from contextlib import redirect_stdout
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
BACKEND_DIR = os.path.join(ROOT_DIR, "backend")
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

RESULTS_DIR = os.path.join(ROOT_DIR, "evaluation", "results")
QUERIES_CSV = os.path.join(ROOT_DIR, "evaluation", "queries.csv")
BENCHMARK_JSON = os.path.join(ROOT_DIR, "data", "evaluation", "benchmark_dataset.json")

CONFIGS: List[Tuple[str, bool, bool]] = [
    ("dense_only", False, False),
    ("version_filter_only", False, True),
    ("glossary_only", True, False),
    ("full_pipeline", True, True),
]

WARMUP_QUERIES = [
    "What is the Pudhumai Penn monthly stipend?",
    "PM-KISAN installment amount per year",
    "CMCHIS family income ceiling Tamil Nadu",
    "Post-Matric SC/ST scholarship allowance",
    "Uzhavar Pathukappu accidental death relief",
]


def _parse_pipe_list(val: str) -> List[str]:
    if not val or not val.strip():
        return []
    return [item.strip() for item in val.split("|") if item.strip()]


def load_queries(csv_path: str = QUERIES_CSV) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    with open(csv_path, "r", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            rows.append(
                {
                    "id": r["id"].strip(),
                    "query": r["query"].strip(),
                    "language": r["language"].strip(),
                    "category": r["category"].strip(),
                    "target_scheme": r["target_scheme"].strip(),
                    "expected_doc_numbers": _parse_pipe_list(r["expected_doc_numbers"]),
                    "expected_pages": [int(p) for p in _parse_pipe_list(r["expected_pages"])],
                    "should_abstain": r["should_abstain"].strip().lower() == "true",
                    "requires_active_version": r["requires_active_version"].strip().lower() == "true",
                    "gold_fact": r["gold_fact"].strip(),
                    "split": r["split"].strip(),
                    "needs_review": r["needs_review"].strip().lower() == "true",
                    "source": r["source"].strip(),
                }
            )
    return rows


def bootstrap_ci(
    values: List[float],
    n_resamples: int = 1000,
    alpha: float = 0.05,
    seed: int = 42,
) -> Dict[str, Any]:
    if not values:
        return {"mean": None, "ci_low": None, "ci_high": None, "n": 0}
    arr = np.asarray(values, dtype=float)
    mean_val = float(np.mean(arr))
    if len(arr) == 1:
        return {"mean": round(mean_val, 4), "ci_low": round(mean_val, 4), "ci_high": round(mean_val, 4), "n": 1}
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(arr), size=(n_resamples, len(arr)))
    boot_means = np.mean(arr[idx], axis=1)
    low = float(np.quantile(boot_means, alpha / 2.0))
    high = float(np.quantile(boot_means, 1.0 - alpha / 2.0))
    return {
        "mean": round(mean_val, 4),
        "ci_low": round(low, 4),
        "ci_high": round(high, 4),
        "n": int(len(arr)),
    }


def latency_stats(latencies_ms: List[float]) -> Dict[str, Optional[float]]:
    if not latencies_ms:
        return {"mean_ms": None, "median_ms": None, "p95_ms": None, "n": 0}
    arr = np.asarray(latencies_ms, dtype=float)
    return {
        "mean_ms": round(float(np.mean(arr)), 2),
        "median_ms": round(float(np.median(arr)), 2),
        "p95_ms": round(float(np.percentile(arr, 95)), 2),
        "n": int(len(arr)),
    }


def compute_doc_and_page_hits(
    retrieved: List[Dict[str, Any]],
    expected_docs: List[str],
    expected_pages: List[int],
) -> Dict[str, Any]:
    """
    Checks both document-level match and strict page-level citation match
    (returned doc matches expected_docs AND returned page_number is in expected_pages).
    """
    doc_rank = 0
    page_rank = 0
    for idx, item in enumerate(retrieved, start=1):
        doc_no = str(item.get("doc_number", ""))
        page_no = int(item.get("page_number", -1))
        doc_match = any(exp == doc_no or exp in doc_no for exp in expected_docs)
        if doc_match and doc_rank == 0:
            doc_rank = idx
        if doc_match and page_no in expected_pages and page_rank == 0:
            page_rank = idx
    return {
        "doc_rank": doc_rank,
        "doc_hit_at_1": 1.0 if doc_rank == 1 else 0.0,
        "doc_hit_at_3": 1.0 if 1 <= doc_rank <= 3 else 0.0,
        "doc_rr": (1.0 / doc_rank) if doc_rank > 0 else 0.0,
        "page_rank": page_rank,
        "page_hit_at_1": 1.0 if page_rank == 1 else 0.0,
        "page_hit_at_3": 1.0 if 1 <= page_rank <= 3 else 0.0,
    }


def check_superseded_leakage(
    retrieved: List[Dict[str, Any]],
    doc_status_map: Dict[str, str],
) -> Dict[str, float]:
    """
    Returns indicators for whether a strictly superseded document (`status == 'superseded'`)
    appears at rank 1 or anywhere in top-k.
    """
    if not retrieved:
        return {"superseded_at_1": 0.0, "superseded_in_top3": 0.0}
    top1_status = doc_status_map.get(str(retrieved[0].get("doc_number", "")), str(retrieved[0].get("status", "")))
    any_sup = any(
        doc_status_map.get(str(r.get("doc_number", "")), str(r.get("status", ""))) == "superseded"
        for r in retrieved[:3]
    )
    return {
        "superseded_at_1": 1.0 if top1_status == "superseded" else 0.0,
        "superseded_in_top3": 1.0 if any_sup else 0.0,
    }


def summarize_retrieval_subset(
    rows: List[Dict[str, Any]],
    n_resamples: int = 1000,
    seed: int = 42,
) -> Dict[str, Any]:
    in_domain = [r for r in rows if not r["should_abstain"]]
    ood = [r for r in rows if r["should_abstain"]]
    ver_traps = [r for r in in_domain if r["category"] == "version_trap"]

    p1_vals = [float(r["doc_hit_at_1"]) for r in in_domain]
    p3_vals = [float(r["doc_hit_at_3"]) for r in in_domain]
    mrr_vals = [float(r["doc_rr"]) for r in in_domain]
    pg1_vals = [float(r["page_hit_at_1"]) for r in in_domain]
    pg3_vals = [float(r["page_hit_at_3"]) for r in in_domain]
    lat_vals = [float(r["latency_ms"]) for r in rows]

    sup1_vals = [float(r["superseded_at_1"]) for r in ver_traps]
    sup3_vals = [float(r["superseded_in_top3"]) for r in ver_traps]

    ood_cosine_only = [float(r["abstained_cosine_only"]) for r in ood]
    ood_with_kw = [float(r["abstained_with_keyword_gate"]) for r in ood]
    ood_no_kw_subset = [float(r["abstained_cosine_only"]) for r in ood if not r["matched_ood_keyword"]]

    return {
        "n_total": len(rows),
        "n_in_domain": len(in_domain),
        "n_ood": len(ood),
        "precision_at_1": bootstrap_ci(p1_vals, n_resamples=n_resamples, seed=seed),
        "precision_at_3": bootstrap_ci(p3_vals, n_resamples=n_resamples, seed=seed + 1),
        "mrr": bootstrap_ci(mrr_vals, n_resamples=n_resamples, seed=seed + 2),
        "page_citation_at_1": bootstrap_ci(pg1_vals, n_resamples=n_resamples, seed=seed + 3),
        "page_citation_at_3": bootstrap_ci(pg3_vals, n_resamples=n_resamples, seed=seed + 4),
        "latency": latency_stats(lat_vals),
        "version_traps": {
            "n": len(ver_traps),
            "superseded_at_1_rate": round(float(np.mean(sup1_vals)), 4) if sup1_vals else None,
            "superseded_in_top3_rate": round(float(np.mean(sup3_vals)), 4) if sup3_vals else None,
            "avoided_superseded_at_1_rate": round(1.0 - float(np.mean(sup1_vals)), 4) if sup1_vals else None,
        },
        "ood_abstention": {
            "n": len(ood),
            "n_without_ood_keyword": len(ood_no_kw_subset),
            "cosine_only_rate": round(float(np.mean(ood_cosine_only)), 4) if ood_cosine_only else None,
            "cosine_only_non_keyword_rate": round(float(np.mean(ood_no_kw_subset)), 4) if ood_no_kw_subset else None,
            "with_keyword_gate_rate": round(float(np.mean(ood_with_kw)), 4) if ood_with_kw else None,
        },
    }


def run_evaluation_benchmark(save_outputs: bool = True) -> Dict[str, Any]:
    from app.config import settings
    from app.db.session import SessionLocal
    from app.models.contradiction import Contradiction
    from app.models.document import GovernmentDocument
    from app.models.eligibility import EligibilityRule
    from app.models.scheme import Scheme
    from app.services.multilingual.translation import CrossLingualService
    from app.services.reasoning.abstention import AbstentionEngine
    from app.services.reasoning.eligibility_engine import DeterministicEligibilityEngine
    from app.services.reasoning.nli_verifier import NLIVerifier
    from app.services.vector_store.chroma_service import ChromaVectorService

    buf = io.StringIO()
    with redirect_stdout(buf):
        _run_body = _execute_benchmark(
            settings,
            SessionLocal,
            Contradiction,
            GovernmentDocument,
            EligibilityRule,
            Scheme,
            CrossLingualService,
            AbstentionEngine,
            DeterministicEligibilityEngine,
            NLIVerifier,
            ChromaVectorService,
            save_outputs,
        )
    stdout_text = buf.getvalue()
    print(stdout_text, end="")

    if save_outputs:
        os.makedirs(RESULTS_DIR, exist_ok=True)
        with open(os.path.join(RESULTS_DIR, "phase1_stdout.txt"), "w", encoding="utf-8") as f:
            f.write(stdout_text)
    return _run_body


def _fmt_ci(ci: Dict[str, Any], as_pct: bool = True) -> str:
    if ci["mean"] is None:
        return "N/A"
    if as_pct:
        return f"{ci['mean']*100:5.1f}% [{ci['ci_low']*100:.1f}-{ci['ci_high']*100:.1f}%] (n={ci['n']})"
    return f"{ci['mean']:.3f} [{ci['ci_low']:.3f}-{ci['ci_high']:.3f}] (n={ci['n']})"


def _execute_benchmark(
    settings,
    SessionLocal,
    Contradiction,
    GovernmentDocument,
    EligibilityRule,
    Scheme,
    CrossLingualService,
    AbstentionEngine,
    DeterministicEligibilityEngine,
    NLIVerifier,
    ChromaVectorService,
    save_outputs: bool,
) -> Dict[str, Any]:
    queries = load_queries(QUERIES_CSV)
    with open(BENCHMARK_JSON, "r", encoding="utf-8") as f:
        bench = json.load(f)

    db = SessionLocal()
    vector_service = ChromaVectorService()
    nli_verifier = NLIVerifier()

    doc_status_map = {d.document_number: d.status for d in db.query(GovernmentDocument).all()}

    print("=" * 92)
    print("REPRODUCIBLE BENCHMARK SUITE (PHASE 1) — MEASURED VALUES ONLY")
    print("=" * 92)
    print(f"Timestamp (UTC): {datetime.now(timezone.utc).isoformat()}")
    print(f"Queries loaded:  {len(queries)} ({sum(1 for q in queries if q['split']=='dev')} dev, {sum(1 for q in queries if q['split']=='test')} test, {sum(1 for q in queries if q['needs_review'])} needs_review)")
    print(f"Embedding model: {settings.EMBEDDING_MODEL} (local_files_only=True)")
    print(f"LLM configured:  GEMINI_API_KEY={'set' if (settings.GEMINI_API_KEY or os.getenv('GEMINI_API_KEY')) else 'NOT SET (offline extractive fallback)'}")
    print(f"OOD threshold:   {AbstentionEngine.get_min_similarity()}")
    print()

    # Warm-up queries BEFORE timing
    print(f"Running {len(WARMUP_QUERIES)} warm-up queries before timing...")
    for wq in WARMUP_QUERIES:
        vector_service.search(wq, top_k=3, prefer_active=True)

    per_query_rows: List[Dict[str, Any]] = []
    config_summaries: Dict[str, Any] = {}

    for cfg_name, use_glossary, prefer_active in CONFIGS:
        cfg_rows: List[Dict[str, Any]] = []
        for q in queries:
            q_text = (
                CrossLingualService.expand_cross_lingual_query(q["query"], q["language"])
                if use_glossary
                else q["query"]
            )
            t0 = time.perf_counter()
            res = vector_service.search(q_text, top_k=3, prefer_active=prefer_active)
            elapsed_ms = (time.perf_counter() - t0) * 1000.0

            res_dicts = [r.to_dict() for r in res]
            top_score = float(res_dicts[0]["score"]) if res_dicts else 0.0
            hits = (
                compute_doc_and_page_hits(res_dicts, q["expected_doc_numbers"], q["expected_pages"])
                if not q["should_abstain"]
                else {
                    "doc_rank": 0,
                    "doc_hit_at_1": 0.0,
                    "doc_hit_at_3": 0.0,
                    "doc_rr": 0.0,
                    "page_rank": 0,
                    "page_hit_at_1": 0.0,
                    "page_hit_at_3": 0.0,
                }
            )
            sup = check_superseded_leakage(res_dicts, doc_status_map)
            matched_kw = any(kw in q["query"].lower() for kw in AbstentionEngine.OOD_KEYWORDS)
            abstained_cosine_only = (not res) or (top_score < AbstentionEngine.get_min_similarity())
            abstained_with_kw = AbstentionEngine.evaluate_abstention(q["query"], res).should_abstain

            row = {
                "config": cfg_name,
                "id": q["id"],
                "split": q["split"],
                "language": q["language"],
                "category": q["category"],
                "should_abstain": q["should_abstain"],
                "requires_active_version": q["requires_active_version"],
                "needs_review": q["needs_review"],
                "top1_doc": res_dicts[0]["doc_number"] if res_dicts else "",
                "top1_page": res_dicts[0]["page_number"] if res_dicts else "",
                "top1_score": round(top_score, 4),
                "top3_docs": "|".join(f"{r['doc_number']}#p{r['page_number']}" for r in res_dicts),
                "latency_ms": round(elapsed_ms, 2),
                "matched_ood_keyword": matched_kw,
                "abstained_cosine_only": int(abstained_cosine_only),
                "abstained_with_keyword_gate": int(abstained_with_kw),
                **hits,
                **sup,
            }
            cfg_rows.append(row)
            per_query_rows.append(row)

        config_summaries[cfg_name] = {
            "use_glossary": use_glossary,
            "prefer_active": prefer_active,
            "all": summarize_retrieval_subset(cfg_rows),
            "dev": summarize_retrieval_subset([r for r in cfg_rows if r["split"] == "dev"]),
            "test": summarize_retrieval_subset([r for r in cfg_rows if r["split"] == "test"]),
            "by_language": {
                "en": summarize_retrieval_subset([r for r in cfg_rows if r["language"] == "en"]),
                "ta_all": summarize_retrieval_subset([r for r in cfg_rows if r["language"] == "ta"]),
                "ta_pure": summarize_retrieval_subset([r for r in cfg_rows if r["category"] == "ta_in_domain"]),
                "ta_codemix": summarize_retrieval_subset([r for r in cfg_rows if r["category"] == "ta_codemix"]),
                "hi": summarize_retrieval_subset([r for r in cfg_rows if r["language"] == "hi"]),
            },
        }

    # Eligibility benchmark
    el_cases = bench["eligibility_test_cases"]
    el_correct = 0
    el_details = []
    for case in el_cases:
        scheme = db.query(Scheme).filter(Scheme.code == case["scheme_code"]).first()
        rules = db.query(EligibilityRule).filter(EligibilityRule.scheme_id == scheme.id).all()
        res = DeterministicEligibilityEngine.evaluate_scheme(
            scheme_code=scheme.code,
            scheme_title=scheme.title_en,
            rules=rules,
            user_profile=case["profile"],
        )
        ok = res.verdict == case["expected_verdict"]
        if ok:
            el_correct += 1
        el_details.append({"case_id": case["case_id"], "expected": case["expected_verdict"], "got": res.verdict, "ok": ok})
    eligibility_acc = el_correct / len(el_cases) if el_cases else None

    # Contradiction DB lookup benchmark
    c_cases = bench["contradiction_test_cases"]
    c_correct = 0
    c_details = []
    for cc in c_cases:
        scheme = db.query(Scheme).filter(Scheme.code == cc["scheme_code"]).first()
        contras = db.query(Contradiction).filter(
            Contradiction.scheme_id == scheme.id,
            Contradiction.topic == cc["topic"],
        ).all()
        ok = bool(
            contras
            and contras[0].primary_doc.document_number == cc["expected_active_doc"]
            and contras[0].conflicting_doc.document_number == cc["expected_superseded_doc"]
        )
        if ok:
            c_correct += 1
        c_details.append({"scheme_code": cc["scheme_code"], "topic": cc["topic"], "ok": ok})
    contradiction_acc = c_correct / len(c_cases) if c_cases else None

    # Expanded claim verification smoke test (uses real NLIVerifier over real top-3 passages)
    pudhumai_passages = vector_service.search("Pudhumai Penn financial assistance stipend Rs 1000 government aided school", top_k=3, prefer_active=True)
    pmkisan_passages = vector_service.search("PM-KISAN Rs 6000 installment income tax exclusion Group D", top_k=3, prefer_active=True)
    cmchis_passages = vector_service.search("CMCHIS Rs 120000 income ceiling Rs 500000 coverage", top_k=3, prefer_active=True)
    claim_cases = [
        ("The scheme grants Rs. 1,000 monthly financial stipend.", "supported", pudhumai_passages),
        ("The scheme grants Rs. 50,000 monthly cash allowance.", "unsupported", pudhumai_passages),
        ("Girl students from Tamil medium government-aided schools are eligible for Rs. 1,000.", "supported", pudhumai_passages),
        ("Private unaided school students are strictly eligible for the scheme.", "contradicted", pudhumai_passages),
        ("PM-KISAN provides Rs. 6,000 per year in three installments of Rs. 2,000.", "supported", pmkisan_passages),
        ("PM-KISAN provides Rs. 24,000 per year in twelve installments.", "unsupported", pmkisan_passages),
        ("CMCHIS enhanced annual family income ceiling is Rs. 1,20,000.", "supported", cmchis_passages),
        ("CMCHIS annual health cover is Rs. 5,00,000 per family per year.", "supported", cmchis_passages),
    ]
    claim_exact = 0
    claim_safe = 0
    claim_results = []
    for text, exp, passages in claim_cases:
        vr = nli_verifier.verify_claims([text], passages)[0]
        exact = vr.status == exp
        safe = (exp == "supported" and vr.status in ("supported", "partially_supported")) or (exp != "supported" and vr.status != "supported")
        if exact:
            claim_exact += 1
        if safe:
            claim_safe += 1
        claim_results.append({
            "claim": text,
            "expected": exp,
            "got": vr.status,
            "confidence": round(vr.confidence, 4),
            "source_doc": vr.source_doc_number,
            "source_page": vr.source_page,
            "exact_match": exact,
            "safe_flag": safe,
        })

    # Logged DB claims distribution
    from app.models.conversation import VerifiedClaim
    db_claim_counts: Dict[str, int] = {}
    for vc in db.query(VerifiedClaim).all():
        db_claim_counts[vc.verification_status] = db_claim_counts.get(vc.verification_status, 0) + 1

    db.close()

    # Print formatted real results
    print("\n--- RETRIEVAL ABLATION BY SPLIT (95% bootstrap CI, 1000 resamples) ---")
    for split_key in ("all", "dev", "test"):
        print(f"\n[Split: {split_key.upper()}]")
        print(f"{'Config':<21} | {'P@1':<26} | {'P@3':<26} | {'MRR':<24} | {'Page@1':<26} | {'Med/p95 ms'}")
        print("-" * 145)
        for cfg_name, _, _ in CONFIGS:
            s = config_summaries[cfg_name][split_key]
            lat = s["latency"]
            print(
                f"{cfg_name:<21} | {_fmt_ci(s['precision_at_1']):<26} | {_fmt_ci(s['precision_at_3']):<26} | "
                f"{_fmt_ci(s['mrr'], as_pct=False):<24} | {_fmt_ci(s['page_citation_at_1']):<26} | "
                f"{lat['median_ms']:.1f} / {lat['p95_ms']:.1f}"
            )

    fp = config_summaries["full_pipeline"]
    print("\n--- FULL PIPELINE BY LANGUAGE (Hindi reported separately, small n) ---")
    for lkey, label in [
        ("en", "English (en)"),
        ("ta_pure", "Tamil pure (ta_in_domain)"),
        ("ta_codemix", "Tamil-English code-mix"),
        ("ta_all", "Tamil all (ta)"),
        ("hi", "Hindi (hi) [SEPARATE]"),
    ]:
        s = fp["by_language"][lkey]
        print(
            f"{label:<28} | P@1={_fmt_ci(s['precision_at_1'])} | P@3={_fmt_ci(s['precision_at_3'])} | MRR={_fmt_ci(s['mrr'], as_pct=False)}"
        )

    print("\n--- VERSION-TRAP & OOD ABSTENTION (REAL MEASURED VALUES) ---")
    for cfg_name, _, _ in CONFIGS:
        vt = config_summaries[cfg_name]["all"]["version_traps"]
        oa = config_summaries[cfg_name]["all"]["ood_abstention"]
        print(
            f"{cfg_name:<21} | Superseded@1={vt['superseded_at_1_rate']*100:5.1f}% | "
            f"OOD abstain (cosine<0.38 only)={oa['cosine_only_rate']*100:5.1f}% "
            f"(non-kw={oa['cosine_only_non_keyword_rate']*100:5.1f}%) | "
            f"with kw gate={oa['with_keyword_gate_rate']*100:5.1f}%"
        )

    print("\n--- COMPARATIVE EVALUATION SUMMARY (NO HARDCODED VALUES) ---")
    base = config_summaries["dense_only"]["all"]
    full = config_summaries["full_pipeline"]["all"]
    full_ta = config_summaries["full_pipeline"]["by_language"]["ta_all"]
    base_ta = config_summaries["dense_only"]["by_language"]["ta_all"]
    print(f"{'Metric':<34} | {'Baseline LLM':<18} | {'Dense-Only RAG':<18} | {'Full Pipeline'}")
    print("-" * 96)
    print(f"{'Hallucination Rate (LLM)':<34} | {'N/A (not measured)':<18} | {'N/A (not measured)':<18} | {'N/A (no LLM key)'}")
    print(f"{'Page Citation Accuracy @1':<34} | {'N/A (not measured)':<18} | {base['page_citation_at_1']['mean']*100:5.1f}%{'':<12} | {full['page_citation_at_1']['mean']*100:5.1f}%")
    print(f"{'Eligibility Accuracy (6 cases)':<34} | {'N/A (not measured)':<18} | {'N/A (not measured)':<18} | {eligibility_acc*100:5.1f}% ({el_correct}/{len(el_cases)})")
    print(f"{'Avoid Superseded @1 (10 traps)':<34} | {'N/A (not measured)':<18} | {base['version_traps']['avoided_superseded_at_1_rate']*100:5.1f}%{'':<12} | {full['version_traps']['avoided_superseded_at_1_rate']*100:5.1f}%")
    print(f"{'Cross-Lingual Recall@3 (Tamil)':<34} | {'N/A (not measured)':<18} | {base_ta['precision_at_3']['mean']*100:5.1f}%{'':<12} | {full_ta['precision_at_3']['mean']*100:5.1f}%")
    print(f"{'OOD Abstention (cosine<0.38)':<34} | {'N/A (not measured)':<18} | {base['ood_abstention']['cosine_only_rate']*100:5.1f}%{'':<12} | {full['ood_abstention']['cosine_only_rate']*100:5.1f}%")
    print(f"{'OOD Abstention (w/ kw gate)':<34} | {'N/A (not measured)':<18} | {base['ood_abstention']['with_keyword_gate_rate']*100:5.1f}%{'':<12} | {full['ood_abstention']['with_keyword_gate_rate']*100:5.1f}%")
    print(f"{'Claim Check (exact / safe)':<34} | {'N/A (not measured)':<18} | {'N/A (not measured)':<18} | {claim_exact}/{len(claim_cases)} exact, {claim_safe}/{len(claim_cases)} safe")
    print(f"{'Contradiction DB Lookup':<34} | {'N/A (not measured)':<18} | {'N/A (not measured)':<18} | {c_correct}/{len(c_cases)}")
    print("=" * 92)

    payload: Dict[str, Any] = {
        "metadata": {
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "embedding_model": settings.EMBEDDING_MODEL,
            "local_files_only": True,
            "llm_configured": bool(settings.GEMINI_API_KEY or os.getenv("GEMINI_API_KEY")),
            "ood_similarity_threshold": AbstentionEngine.get_min_similarity(),
            "warmup_queries": len(WARMUP_QUERIES),
            "bootstrap_resamples": 1000,
            "queries_csv": "evaluation/queries.csv",
            "n_queries": len(queries),
            "n_dev": sum(1 for q in queries if q["split"] == "dev"),
            "n_test": sum(1 for q in queries if q["split"] == "test"),
            "n_needs_review": sum(1 for q in queries if q["needs_review"]),
        },
        "retrieval": config_summaries,
        "eligibility": {
            "correct": el_correct,
            "total": len(el_cases),
            "accuracy": round(eligibility_acc, 4) if eligibility_acc is not None else None,
            "details": el_details,
        },
        "contradictions": {
            "correct": c_correct,
            "total": len(c_cases),
            "accuracy": round(contradiction_acc, 4) if contradiction_acc is not None else None,
            "details": c_details,
        },
        "claim_verification_smoke": {
            "exact_correct": claim_exact,
            "safe_correct": claim_safe,
            "total": len(claim_cases),
            "exact_accuracy": round(claim_exact / len(claim_cases), 4),
            "safe_accuracy": round(claim_safe / len(claim_cases), 4),
            "details": claim_results,
        },
        "db_logged_claims": db_claim_counts,
        "baseline_llm_metrics": {
            "hallucination_rate": None,
            "note": "Not measured — no GEMINI_API_KEY / LLM API key configured offline.",
        },
    }

    if save_outputs:
        os.makedirs(RESULTS_DIR, exist_ok=True)
        with open(os.path.join(RESULTS_DIR, "phase1_metrics.json"), "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2, ensure_ascii=False)
        if per_query_rows:
            with open(os.path.join(RESULTS_DIR, "phase1_per_query.csv"), "w", encoding="utf-8", newline="") as f:
                w = csv.DictWriter(f, fieldnames=list(per_query_rows[0].keys()))
                w.writeheader()
                w.writerows(per_query_rows)

    return payload


if __name__ == "__main__":
    run_evaluation_benchmark(save_outputs=True)
