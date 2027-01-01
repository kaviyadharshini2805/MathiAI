import csv
import ctypes
import ctypes.wintypes as wt
import gc
import json
import os
import sys
import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Tuple

import numpy as np

# NumPy 2.0 compatibility shim for ChromaDB 0.4.x
if not hasattr(np, "float_"):
    np.float_ = np.float64
if not hasattr(np, "int_"):
    np.int_ = np.int64
if not hasattr(np, "uint"):
    np.uint = np.uint64

os.environ["ANONYMIZED_TELEMETRY"] = "False"
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
BACKEND_DIR = os.path.join(ROOT_DIR, "backend")
EVAL_DIR = os.path.join(ROOT_DIR, "evaluation")
for p in (BACKEND_DIR, EVAL_DIR):
    if p not in sys.path:
        sys.path.insert(0, p)

import chromadb
from chromadb.config import Settings as ChromaSettings
from run_benchmark import (
    QUERIES_CSV,
    RESULTS_DIR,
    WARMUP_QUERIES,
    bootstrap_ci,
    check_superseded_leakage,
    compute_doc_and_page_hits,
    latency_stats,
    load_queries,
)
from app.db.session import SessionLocal
from app.models.document import DocumentChunk, GovernmentDocument
from app.services.multilingual.translation import CrossLingualService

PHASE2_CACHE_HUB = os.path.join(ROOT_DIR, "models", "phase2_cache", "hub")
E5_CHROMA_DIR = os.path.join(ROOT_DIR, "chroma_data_e5_small")
E5_COLLECTION_NAME = "gov_schemes_e5_small"
E5_REPO = "intfloat/multilingual-e5-small"
MINILM_CHROMA_DIR = os.path.join(ROOT_DIR, "chroma_data")
MINILM_COLLECTION_NAME = "gov_schemes_knowledge"

EXCLUDED_SUPERSEDED_IN_PART_IDS = {"Q2_TA", "Q26_TA"}


def get_peak_rss_mb() -> float:
    try:
        import psutil
        return round(psutil.Process(os.getpid()).memory_info().peak_wset / (1024 * 1024), 1)
    except Exception:
        pass
    try:
        class PROCESS_MEMORY_COUNTERS(ctypes.Structure):
            _fields_ = [
                ("cb", wt.DWORD),
                ("PageFaultCount", wt.DWORD),
                ("PeakWorkingSetSize", ctypes.c_size_t),
                ("WorkingSetSize", ctypes.c_size_t),
                ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                ("PagefileUsage", ctypes.c_size_t),
                ("PeakPagefileUsage", ctypes.c_size_t),
            ]

        k32 = ctypes.windll.kernel32
        k32.GetCurrentProcess.restype = wt.HANDLE
        psapi = ctypes.windll.psapi
        psapi.GetProcessMemoryInfo.argtypes = [wt.HANDLE, ctypes.POINTER(PROCESS_MEMORY_COUNTERS), wt.DWORD]
        psapi.GetProcessMemoryInfo.restype = wt.BOOL
        pmc = PROCESS_MEMORY_COUNTERS()
        pmc.cb = ctypes.sizeof(pmc)
        if psapi.GetProcessMemoryInfo(k32.GetCurrentProcess(), ctypes.byref(pmc), pmc.cb):
            return round(pmc.PeakWorkingSetSize / (1024 * 1024), 1)
    except Exception:
        pass
    return -1.0


def _find_local_snapshot(repo_id: str) -> str:
    direct = os.path.join(ROOT_DIR, "models", "phase2_cache", repo_id.replace("/", "__"))
    if os.path.isdir(direct) and os.path.exists(os.path.join(direct, "config.json")):
        return direct
    folder = "models--" + repo_id.replace("/", "--")
    snaps = os.path.join(PHASE2_CACHE_HUB, folder, "snapshots")
    entries = [os.path.join(snaps, d) for d in os.listdir(snaps) if os.path.isdir(os.path.join(snaps, d))]
    if not entries:
        raise FileNotFoundError(f"No snapshot found for {repo_id} in {direct} or {snaps}")
    return entries[0]


def _query_collection(collection, embedding: List[float], top_k: int, prefer_active: bool) -> List[Dict[str, Any]]:
    where = {"status": {"$ne": "superseded"}} if prefer_active else None
    res = collection.query(query_embeddings=[embedding], n_results=top_k, where=where)
    out = []
    if not res or not res["ids"] or not res["ids"][0]:
        return out
    for i in range(len(res["ids"][0])):
        meta = res["metadatas"][0][i] if res["metadatas"] else {}
        dist = float(res["distances"][0][i]) if res.get("distances") else 0.0
        out.append({
            "chunk_id": res["ids"][0][i],
            "doc_number": str(meta.get("doc_number", "")),
            "scheme_code": str(meta.get("scheme_code", "")),
            "page_number": int(meta.get("page_number", 1)),
            "status": str(meta.get("status", "active")),
            "score": round(max(0.0, 1.0 - dist), 4),
            "content": res["documents"][0][i],
        })
    return out


def _build_e5_index_if_needed(model, db) -> Any:
    os.makedirs(E5_CHROMA_DIR, exist_ok=True)
    client = chromadb.PersistentClient(path=E5_CHROMA_DIR, settings=ChromaSettings(anonymized_telemetry=False))
    collection = client.get_or_create_collection(name=E5_COLLECTION_NAME, metadata={"hnsw:space": "cosine"})

    chunks = db.query(DocumentChunk).all()
    if collection.count() == len(chunks) and len(chunks) > 0:
        print(f"E5 index already populated ({collection.count()} chunks) in {E5_CHROMA_DIR}.")
        return collection

    print(f"Indexing {len(chunks)} chunks into {E5_CHROMA_DIR} ({E5_COLLECTION_NAME})...")
    ids, docs, metas, passages = [], [], [], []
    for ch in chunks:
        doc: GovernmentDocument = ch.document
        ids.append(ch.id)
        docs.append(ch.content)
        passages.append("passage: " + ch.content)
        metas.append({
            "document_id": doc.id,
            "doc_number": doc.document_number,
            "scheme_code": doc.scheme.code,
            "scheme_title": doc.scheme.title_en,
            "page_number": ch.page_number,
            "effective_date": str(doc.effective_date),
            "status": doc.status,
            "source_url": doc.source_url,
        })
    embeddings = model.encode(passages, show_progress_bar=False, normalize_embeddings=True).tolist()
    collection.upsert(ids=ids, embeddings=embeddings, documents=docs, metadatas=metas)
    print(f"Indexed {collection.count()} chunks into {E5_CHROMA_DIR}.")
    return collection


def _summarize_slice(rows: List[Dict[str, Any]], seed: int = 42) -> Dict[str, Any]:
    in_dom = [r for r in rows if not r["should_abstain"]]
    ver = [r for r in in_dom if r["category"] == "version_trap"]
    sup1 = [float(r["superseded_at_1"]) for r in ver]
    return {
        "n_in_domain": len(in_dom),
        "precision_at_1": bootstrap_ci([float(r["doc_hit_at_1"]) for r in in_dom], seed=seed),
        "precision_at_3": bootstrap_ci([float(r["doc_hit_at_3"]) for r in in_dom], seed=seed + 1),
        "mrr": bootstrap_ci([float(r["doc_rr"]) for r in in_dom], seed=seed + 2),
        "page_citation_at_1": bootstrap_ci([float(r["page_hit_at_1"]) for r in in_dom], seed=seed + 3),
        "latency": latency_stats([float(r["latency_ms"]) for r in in_dom]),
        "version_traps": {
            "n": len(ver),
            "superseded_at_1_rate": round(float(np.mean(sup1)), 4) if sup1 else None,
        },
    }


def _classify_tamil_failure(row: Dict[str, Any], query_text: str, use_glossary: bool) -> str:
    expanded = CrossLingualService.expand_cross_lingual_query(query_text, "ta")
    matched_terms = [t for t in CrossLingualService.TAMIL_GLOSSARY if t in query_text]
    if row["doc_hit_at_1"] == 1.0 and row["page_hit_at_1"] == 0.0:
        return "wrong_page"
    if not matched_terms:
        return "glossary_gap_no_term_matched"
    if row["doc_rank"] > 1:
        if any(p in row["top3_docs"] for p in ("G.O. (Ms) No. 265", "G.O. (Ms) No. 12", "G.O. (Ms) No. 412")):
            return "ranking_collision_partial_glossary"
        return "wrong_rank_in_top3"
    if use_glossary and expanded != query_text:
        return "glossary_incomplete_or_wrong_doc"
    return "wrong_document"


def run_phase2_retrieval():
    from sentence_transformers import SentenceTransformer

    os.makedirs(RESULTS_DIR, exist_ok=True)
    all_queries = load_queries(QUERIES_CSV)
    excluded_rows = [q for q in all_queries if q["id"] in EXCLUDED_SUPERSEDED_IN_PART_IDS]
    eval_queries = [q for q in all_queries if q["id"] not in EXCLUDED_SUPERSEDED_IN_PART_IDS and not q["should_abstain"]]

    db = SessionLocal()
    doc_status_map = {d.document_number: d.status for d in db.query(GovernmentDocument).all()}

    per_query_all: List[Dict[str, Any]] = []
    excluded_results: List[Dict[str, Any]] = []
    config_summaries: Dict[str, Any] = {}
    model_ram_mb: Dict[str, float] = {}

    model_specs: List[Tuple[str, str, str, str, bool]] = [
        ("minilm", "all-MiniLM-L6-v2", MINILM_CHROMA_DIR, MINILM_COLLECTION_NAME, False),
        ("e5_small", E5_REPO, E5_CHROMA_DIR, E5_COLLECTION_NAME, True),
    ]

    for m_key, m_name, c_dir, c_name, is_e5 in model_specs:
        print(f"\n=== Loading model: {m_name} ===")
        if is_e5:
            local_path = _find_local_snapshot(E5_REPO)
            model = SentenceTransformer(local_path, device="cpu", local_files_only=True)
            collection = _build_e5_index_if_needed(model, db)
        else:
            model = SentenceTransformer("all-MiniLM-L6-v2", device="cpu", local_files_only=True)
            client = chromadb.PersistentClient(path=c_dir, settings=ChromaSettings(anonymized_telemetry=False))
            collection = client.get_collection(name=c_name)

        # Warm-up (5 queries)
        for wq in WARMUP_QUERIES:
            q_in = ("query: " + wq) if is_e5 else wq
            emb = model.encode(q_in, show_progress_bar=False, normalize_embeddings=True).tolist()
            _query_collection(collection, emb, top_k=3, prefer_active=True)

        for use_glossary in (False, True):
            cfg_name = f"{m_key}_{'with_glossary' if use_glossary else 'no_glossary'}"
            cfg_rows = []
            for q in eval_queries:
                q_base = CrossLingualService.expand_cross_lingual_query(q["query"], q["language"]) if use_glossary else q["query"]
                q_in = ("query: " + q_base) if is_e5 else q_base
                t0 = time.perf_counter()
                emb = model.encode(q_in, show_progress_bar=False, normalize_embeddings=True).tolist()
                res = _query_collection(collection, emb, top_k=3, prefer_active=True)
                elapsed_ms = (time.perf_counter() - t0) * 1000.0

                hits = compute_doc_and_page_hits(res, q["expected_doc_numbers"], q["expected_pages"])
                sup = check_superseded_leakage(res, doc_status_map)
                row = {
                    "config": cfg_name,
                    "model": m_key,
                    "use_glossary": use_glossary,
                    "id": q["id"],
                    "split": q["split"],
                    "language": q["language"],
                    "category": q["category"],
                    "should_abstain": q["should_abstain"],
                    "expected_doc_numbers": "|".join(q["expected_doc_numbers"]),
                    "expected_pages": "|".join(str(p) for p in q["expected_pages"]),
                    "top1_doc": res[0]["doc_number"] if res else "",
                    "top1_page": res[0]["page_number"] if res else "",
                    "top1_score": res[0]["score"] if res else 0.0,
                    "top3_docs": "|".join(f"{r['doc_number']}#p{r['page_number']}" for r in res),
                    "latency_ms": round(elapsed_ms, 2),
                    **hits,
                    **sup,
                }
                cfg_rows.append(row)
                per_query_all.append(row)

            # Check version traps WITHOUT version filter (sanity check)
            vt_unfiltered = []
            for q in eval_queries:
                if q["category"] != "version_trap":
                    continue
                q_base = CrossLingualService.expand_cross_lingual_query(q["query"], q["language"]) if use_glossary else q["query"]
                q_in = ("query: " + q_base) if is_e5 else q_base
                emb = model.encode(q_in, show_progress_bar=False, normalize_embeddings=True).tolist()
                res_u = _query_collection(collection, emb, top_k=3, prefer_active=False)
                vt_unfiltered.append(check_superseded_leakage(res_u, doc_status_map)["superseded_at_1"])

            config_summaries[cfg_name] = {
                "model": m_key,
                "use_glossary": use_glossary,
                "all": _summarize_slice(cfg_rows),
                "dev": _summarize_slice([r for r in cfg_rows if r["split"] == "dev"]),
                "test": _summarize_slice([r for r in cfg_rows if r["split"] == "test"]),
                "by_language": {
                    "en": _summarize_slice([r for r in cfg_rows if r["language"] == "en"]),
                    "ta_pure": _summarize_slice([r for r in cfg_rows if r["category"] == "ta_in_domain"]),
                    "ta_codemix": _summarize_slice([r for r in cfg_rows if r["category"] == "ta_codemix"]),
                    "ta_all": _summarize_slice([r for r in cfg_rows if r["language"] == "ta"]),
                    "hi": _summarize_slice([r for r in cfg_rows if r["language"] == "hi"]),
                },
                "version_trap_unfiltered_superseded_at_1": round(float(np.mean(vt_unfiltered)), 4) if vt_unfiltered else None,
            }

        # Record excluded Q2_TA and Q26_TA separately for Phase 4 tracking
        for q in excluded_rows:
            q_base = CrossLingualService.expand_cross_lingual_query(q["query"], q["language"])
            q_in = ("query: " + q_base) if is_e5 else q_base
            emb = model.encode(q_in, show_progress_bar=False, normalize_embeddings=True).tolist()
            res = _query_collection(collection, emb, top_k=3, prefer_active=True)
            excluded_results.append({
                "model": m_key,
                "id": q["id"],
                "query": q["query"],
                "expected": f"{'|'.join(q['expected_doc_numbers'])}#p{'|'.join(str(p) for p in q['expected_pages'])}",
                "top3": "|".join(f"{r['doc_number']}#p{r['page_number']} ({r['score']})" for r in res),
                "issue": "superseded_in_part (G.O. 12 vs G.O. 34) — deferred to Phase 4 clause-level supersession",
            })

        model_ram_mb[m_key] = get_peak_rss_mb()
        print(f"Peak process RSS after {m_key}: {model_ram_mb[m_key]} MB")
        del model
        gc.collect()

    db.close()

    # DEV-only winner selection (never pick from TEST!)
    dev_ranked = sorted(
        config_summaries.items(),
        key=lambda kv: (kv[1]["dev"]["mrr"]["mean"], kv[1]["dev"]["precision_at_1"]["mean"]),
        reverse=True,
    )
    winner_name, winner_stats = dev_ranked[0]

    # Build Tamil pure error analysis table for MiniLM (with glossary) vs E5 (no/with glossary)
    lookup = {(r["config"], r["id"]): r for r in per_query_all}
    query_map = {q["id"]: q for q in eval_queries}
    ta_pure_ids = [q["id"] for q in eval_queries if q["category"] == "ta_in_domain"]
    error_rows = []
    for qid in ta_pure_ids:
        rm = lookup[("minilm_with_glossary", qid)]
        if rm["doc_hit_at_1"] == 1.0 and rm["page_hit_at_1"] == 1.0:
            continue
        re_no = lookup[("e5_small_no_glossary", qid)]
        re_g = lookup[("e5_small_with_glossary", qid)]
        q = query_map[qid]
        matched_terms = [t for t in CrossLingualService.TAMIL_GLOSSARY if t in q["query"]]
        error_rows.append({
            "id": qid,
            "split": q["split"],
            "query": q["query"],
            "expected": f"{rm['expected_doc_numbers']}#p{rm['expected_pages']}",
            "minilm_top1": f"{rm['top1_doc']}#p{rm['top1_page']} ({rm['top1_score']})",
            "minilm_rank": rm["doc_rank"],
            "minilm_matched_glossary_terms": "|".join(matched_terms) if matched_terms else "(none)",
            "minilm_failure_reason": _classify_tamil_failure(rm, q["query"], True),
            "e5_no_glossary_rank": re_no["doc_rank"],
            "e5_no_glossary_top1": f"{re_no['top1_doc']}#p{re_no['top1_page']} ({re_no['top1_score']})",
            "e5_with_glossary_rank": re_g["doc_rank"],
            "e5_with_glossary_top1": f"{re_g['top1_doc']}#p{re_g['top1_page']} ({re_g['top1_score']})",
        })

    # Save outputs
    metrics_payload = {
        "metadata": {
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "n_in_domain_compared": len(eval_queries),
            "n_dev_compared": sum(1 for q in eval_queries if q["split"] == "dev"),
            "n_test_compared": sum(1 for q in eval_queries if q["split"] == "test"),
            "excluded_ids": sorted(EXCLUDED_SUPERSEDED_IN_PART_IDS),
            "skipped_models": {
                "BAAI/bge-m3": "Skipped (~2.27 GB FP32; host has 8.4 GB RAM total / 1.7 GB available, CPU-only)",
            },
            "peak_rss_mb_cumulative": model_ram_mb,
            "warmup_queries": len(WARMUP_QUERIES),
            "bootstrap_resamples": 1000,
            "chroma_e5_dir": "chroma_data_e5_small",
            "live_chroma_untouched": True,
        },
        "configs": config_summaries,
        "dev_winner": {
            "config": winner_name,
            "selection_criterion": "highest DEV MRR (tie-break: DEV P@1), excluding Q2_TA and Q26_TA",
            "dev_mrr": winner_stats["dev"]["mrr"],
            "dev_p1": winner_stats["dev"]["precision_at_1"],
            "test_confirmation_mrr": winner_stats["test"]["mrr"],
            "test_confirmation_p1": winner_stats["test"]["precision_at_1"],
            "test_confirmation_p3": winner_stats["test"]["precision_at_3"],
        },
        "excluded_clause_level_supersession_phase4": excluded_results,
        "tamil_pure_error_analysis_count": len(error_rows),
        "tamil_pure_error_analysis": error_rows,
    }

    with open(os.path.join(RESULTS_DIR, "phase2_retrieval_metrics.json"), "w", encoding="utf-8") as f:
        json.dump(metrics_payload, f, indent=2, ensure_ascii=False)
    with open(os.path.join(RESULTS_DIR, "phase2_retrieval_per_query.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(per_query_all[0].keys()))
        w.writeheader()
        w.writerows(per_query_all)
    if error_rows:
        with open(os.path.join(RESULTS_DIR, "phase2_tamil_error_analysis.csv"), "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(error_rows[0].keys()))
            w.writeheader()
            w.writerows(error_rows)

    print("\n" + "=" * 96)
    print(f"PHASE 2 RETRIEVAL COMPARISON (n={len(eval_queries)} in-domain; Q2_TA & Q26_TA excluded)")
    print("=" * 96)
    for split_key in ("dev", "test", "all"):
        print(f"\n[{split_key.upper()}]")
        for cfg_name, s in config_summaries.items():
            sl = s[split_key]
            print(
                f"  {cfg_name:<24} | P@1={sl['precision_at_1']['mean']*100:5.1f}% [{sl['precision_at_1']['ci_low']*100:.1f}-{sl['precision_at_1']['ci_high']*100:.1f}%] "
                f"| P@3={sl['precision_at_3']['mean']*100:5.1f}% | MRR={sl['mrr']['mean']:.3f} [{sl['mrr']['ci_low']:.3f}-{sl['mrr']['ci_high']:.3f}] "
                f"| Pg@1={sl['page_citation_at_1']['mean']*100:5.1f}% | med/p95={sl['latency']['median_ms']:.1f}/{sl['latency']['p95_ms']:.1f}ms"
            )
    print("\n[BY LANGUAGE — FULL COMPARISON]")
    for cfg_name, s in config_summaries.items():
        bl = s["by_language"]
        print(
            f"  {cfg_name:<24} | EN={bl['en']['precision_at_1']['mean']*100:5.1f}%/{bl['en']['precision_at_3']['mean']*100:5.1f}% "
            f"| TA-pure={bl['ta_pure']['precision_at_1']['mean']*100:5.1f}%/{bl['ta_pure']['precision_at_3']['mean']*100:5.1f}% "
            f"| TA-mix={bl['ta_codemix']['precision_at_1']['mean']*100:5.1f}%/{bl['ta_codemix']['precision_at_3']['mean']*100:5.1f}% "
            f"| HI*(n=5)={bl['hi']['precision_at_1']['mean']*100:5.1f}%/{bl['hi']['precision_at_3']['mean']*100:5.1f}%"
        )
    print(f"\nDEV-selected winner: {winner_name} (DEV MRR={winner_stats['dev']['mrr']['mean']:.3f}, TEST MRR={winner_stats['test']['mrr']['mean']:.3f})")
    print(f"Pure-Tamil failing rows analyzed under MiniLM: {len(error_rows)}")
    return metrics_payload


if __name__ == "__main__":
    run_phase2_retrieval()
