"""
Phase 4 Part B — Clause-level supersession evaluation (offline, zero Chroma mutation).
Runs MiniLM and E5-small in separate subprocesses to stay within limited RAM.

Reports:
1. Q2_TA and Q26_TA before/after rank case study (ranks only, not statistics).
2. Non-regression query about a private unaided school (must still retrieve G.O. 12 Clause 3.4).
3. Full in-domain benchmark metrics before vs after (ALL, DEV, TEST, incl. Q2_TA & Q26_TA)
   for MiniLM (full_pipeline) and E5-small (no glossary).
"""
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from typing import Any, Dict, List

import numpy as np

os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"
os.environ["ANONYMIZED_TELEMETRY"] = "False"
os.environ.setdefault("SECRET_KEY", "eval-script-unused-key")

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
BACKEND_DIR = os.path.join(ROOT_DIR, "backend")
EVAL_DIR = os.path.join(ROOT_DIR, "evaluation")
RESULTS_DIR = os.path.join(EVAL_DIR, "results")

PRIVATE_SCHOOL_QUERY = "Are students from private unaided schools eligible for Pudhumai Penn scheme?"
CASE_STUDY_IDS = ("Q2_TA", "Q26_TA")


def _summarize_metrics(rows_eval: List[Dict[str, Any]], use_boot: bool = True) -> Dict[str, Any]:
    sys.path.insert(0, EVAL_DIR)
    from run_benchmark import bootstrap_ci

    p1 = [r["doc_hit_at_1"] for r in rows_eval]
    p3 = [r["doc_hit_at_3"] for r in rows_eval]
    rr = [r["doc_rr"] for r in rows_eval]
    pg1 = [r["page_hit_at_1"] for r in rows_eval]
    if use_boot and rows_eval:
        return {
            "n": len(rows_eval),
            "p1": bootstrap_ci(p1),
            "p3": bootstrap_ci(p3),
            "mrr": bootstrap_ci(rr),
            "page_at_1": bootstrap_ci(pg1),
        }
    return {
        "n": len(rows_eval),
        "p1": round(float(np.mean(p1)), 4) if p1 else 0.0,
        "p3": round(float(np.mean(p3)), 4) if p3 else 0.0,
        "mrr": round(float(np.mean(rr)), 4) if rr else 0.0,
        "page_at_1": round(float(np.mean(pg1)), 4) if pg1 else 0.0,
    }


def _eval_model(model_tag: str, model_name: str, use_glossary: bool, out_path: str) -> None:
    os.environ["EMBEDDING_MODEL"] = model_name
    os.environ["USE_CROSS_LINGUAL_GLOSSARY"] = "true" if use_glossary else "false"
    for p in (BACKEND_DIR, EVAL_DIR):
        if p not in sys.path:
            sys.path.insert(0, p)

    from run_benchmark import compute_doc_and_page_hits, load_queries
    from app.services.multilingual.language_detector import LanguageDetector
    from app.services.multilingual.translation import CrossLingualService
    from app.services.vector_store.chroma_service import ChromaVectorService

    vs = ChromaVectorService()
    queries = [q for q in load_queries() if not q["should_abstain"]]

    def run_pass(apply_cs: bool):
        per_q = []
        case_study = {}
        for q in queries:
            qtext = q["query"]
            if use_glossary:
                lang = LanguageDetector.detect_language(qtext)
                qtext = CrossLingualService.expand_cross_lingual_query(qtext, lang)
            res = vs.search(qtext, top_k=5, prefer_active=True, apply_clause_supersession=apply_cs)
            hits = compute_doc_and_page_hits([r.to_dict() for r in res], q["expected_doc_numbers"], q["expected_pages"])
            per_q.append({"id": q["id"], "split": q["split"], **hits})
            if q["id"] in CASE_STUDY_IDS:
                res20 = vs.search(qtext, top_k=20, prefer_active=True, apply_clause_supersession=apply_cs)
                rank_go34 = next((i + 1 for i, r in enumerate(res20) if r.doc_number == "G.O. (Ms) No. 34"), None)
                rank_go12_p2 = next((i + 1 for i, r in enumerate(res20) if r.doc_number == "G.O. (Ms) No. 12" and r.page_number == 2), None)
                top3 = [
                    {
                        "rank": i + 1,
                        "doc": r.doc_number,
                        "page": r.page_number,
                        "score": round(r.score, 4),
                        "amendment_note": r.amendment_note,
                    }
                    for i, r in enumerate(res20[:3])
                ]
                case_study[q["id"]] = {
                    "rank_go34_p1": rank_go34,
                    "rank_go12_p2": rank_go12_p2,
                    "top3": top3,
                }
        return per_q, case_study

    before_rows, before_cs = run_pass(apply_cs=False)
    after_rows, after_cs = run_pass(apply_cs=True)

    # Non-regression query about private unaided school (check both top-5 and top-20 ranks honestly)
    priv_before = vs.search(PRIVATE_SCHOOL_QUERY, top_k=20, prefer_active=True, apply_clause_supersession=False)
    priv_after = vs.search(PRIVATE_SCHOOL_QUERY, top_k=20, prefer_active=True, apply_clause_supersession=True)
    rank_priv_before = next(
        (i + 1 for i, r in enumerate(priv_before) if r.doc_number == "G.O. (Ms) No. 12" and r.page_number == 2 and "private unaided" in r.content.lower()),
        None,
    )
    rank_priv_after = next(
        (i + 1 for i, r in enumerate(priv_after) if r.doc_number == "G.O. (Ms) No. 12" and r.page_number == 2 and "private unaided" in r.content.lower()),
        None,
    )
    priv_note = priv_after[rank_priv_after - 1].amendment_note if rank_priv_after else None
    priv_found = [
        {
            "rank": i + 1,
            "doc": r.doc_number,
            "page": r.page_number,
            "score": round(r.score, 4),
            "contains_private_unaided": "private unaided" in r.content.lower(),
            "amendment_note": r.amendment_note,
        }
        for i, r in enumerate(priv_after[:5])
    ]

    payload = {
        "model_tag": model_tag,
        "embedding_model": model_name,
        "use_glossary": use_glossary,
        "n_in_domain": len(queries),
        "case_study_ranks_not_stats": {
            qid: {"before": before_cs[qid], "after": after_cs[qid]} for qid in CASE_STUDY_IDS
        },
        "private_unaided_non_regression": {
            "query": PRIVATE_SCHOOL_QUERY,
            "rank_go12_clause_3_4_before": rank_priv_before,
            "rank_go12_clause_3_4_after": rank_priv_after,
            "retrieved_in_top5_after": (rank_priv_after is not None and rank_priv_after <= 5),
            "retrieved_in_top20_after": (rank_priv_after is not None),
            "amendment_note_attached": bool(priv_note),
            "top5_after": priv_found,
        },
        "benchmark_before": {
            "all": _summarize_metrics(before_rows),
            "dev": _summarize_metrics([r for r in before_rows if r["split"] == "dev"]),
            "test": _summarize_metrics([r for r in before_rows if r["split"] == "test"]),
        },
        "benchmark_after": {
            "all": _summarize_metrics(after_rows),
            "dev": _summarize_metrics([r for r in after_rows if r["split"] == "dev"]),
            "test": _summarize_metrics([r for r in after_rows if r["split"] == "test"]),
        },
    }
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, ensure_ascii=False)


def _run_all() -> None:
    os.makedirs(RESULTS_DIR, exist_ok=True)
    tmp_ml = os.path.join(RESULTS_DIR, "_tmp_cs_minilm.json")
    tmp_e5 = os.path.join(RESULTS_DIR, "_tmp_cs_e5.json")
    subprocess.run([sys.executable, __file__, "--worker", "minilm_full", "sentence-transformers/all-MiniLM-L6-v2", "1", tmp_ml], check=True)
    subprocess.run([sys.executable, __file__, "--worker", "e5_small_no_glossary", "intfloat/multilingual-e5-small", "0", tmp_e5], check=True)

    ml = json.load(open(tmp_ml, encoding="utf-8"))
    e5 = json.load(open(tmp_e5, encoding="utf-8"))
    os.remove(tmp_ml)
    os.remove(tmp_e5)

    out_path = os.path.join(RESULTS_DIR, "phase4_clause_supersession.json")
    final = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "rule": "Fixed deterministic PROMOTION on top-20 candidates (zero tuned constants): move the earliest superseding chunk in top-20 to just before the flagged chunk (only if ranked below it); leave all other chunks in order.",
        "future_work": "Clause-boundary chunking (splitting G.O. 12 p2 so Clauses 3.1/3.3 are separated from 3.2/3.4) is NOT implemented and is noted as future work.",
        "models": {
            "minilm_full": ml,
            "e5_small_no_glossary": e5,
        },
    }
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(final, f, indent=2, ensure_ascii=False)
    print(f"Saved {out_path}")
    for tag, blob in final["models"].items():
        print(f"\n=== {tag} ===")
        for qid in CASE_STUDY_IDS:
            b = blob["case_study_ranks_not_stats"][qid]["before"]
            a = blob["case_study_ranks_not_stats"][qid]["after"]
            print(f"  {qid}: G.O.34 rank {b['rank_go34_p1']}->{a['rank_go34_p1']} | G.O.12 p2 rank {b['rank_go12_p2']}->{a['rank_go12_p2']}")
        pn = blob["private_unaided_non_regression"]
        print(f"  private_unaided Clause 3.4 rank: {pn['rank_go12_clause_3_4_before']}->{pn['rank_go12_clause_3_4_after']} (top5={pn['retrieved_in_top5_after']}, top20={pn['retrieved_in_top20_after']}, note={pn['amendment_note_attached']})")
        ba = blob["benchmark_before"]["all"]
        aa = blob["benchmark_after"]["all"]
        print(f"  ALL before: P@1={ba['p1']['mean']:.4f} P@3={ba['p3']['mean']:.4f} MRR={ba['mrr']['mean']:.4f} Page@1={ba['page_at_1']['mean']:.4f}")
        print(f"  ALL after : P@1={aa['p1']['mean']:.4f} P@3={aa['p3']['mean']:.4f} MRR={aa['mrr']['mean']:.4f} Page@1={aa['page_at_1']['mean']:.4f}")


if __name__ == "__main__":
    if len(sys.argv) == 6 and sys.argv[1] == "--worker":
        _eval_model(sys.argv[2], sys.argv[3], sys.argv[4] == "1", sys.argv[5])
    else:
        _run_all()
