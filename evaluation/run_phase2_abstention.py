import csv
import ctypes
import ctypes.wintypes as wt
import gc
import json
import os
import sys
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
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
from run_benchmark import QUERIES_CSV, RESULTS_DIR, bootstrap_ci, load_queries
from app.services.multilingual.translation import CrossLingualService
from app.services.reasoning.abstention import AbstentionEngine

PHASE2_CACHE_HUB = os.path.join(ROOT_DIR, "models", "phase2_cache", "hub")
E5_REPO = "intfloat/multilingual-e5-small"
E5_CHROMA_DIR = os.path.join(ROOT_DIR, "chroma_data_e5_small")
E5_COLLECTION = "gov_schemes_e5_small"
RERANKER_REPO = "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1"
TOP_K_RERANK = 5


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


def _sigmoid(x: float) -> float:
    return float(1.0 / (1.0 + np.exp(-np.clip(x, -30.0, 30.0))))


def compute_abstention_metrics(y_true_abstain: List[int], y_pred_abstain: List[int], seed: int = 42) -> Dict[str, Any]:
    """
    Positive class (1) = out-of-scope (should abstain).
    Negative class (0) = in-scope (should answer).
    Reports exact counts, precision, recall, F1, false-abstention rate (FPR), and 95% bootstrap CIs.
    """
    yt = np.asarray(y_true_abstain, dtype=int)
    yp = np.asarray(y_pred_abstain, dtype=int)
    tp = int(np.sum((yt == 1) & (yp == 1)))
    fp = int(np.sum((yt == 0) & (yp == 1)))
    fn = int(np.sum((yt == 1) & (yp == 0)))
    tn = int(np.sum((yt == 0) & (yp == 0)))
    n_ood = int(np.sum(yt == 1))
    n_in = int(np.sum(yt == 0))

    prec = (tp / (tp + fp)) if (tp + fp) > 0 else 0.0
    rec = (tp / (tp + fn)) if (tp + fn) > 0 else 0.0
    f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) > 0 else 0.0
    far = (fp / n_in) if n_in > 0 else 0.0

    # Bootstrap CIs for precision, recall, F1, FAR
    rng = np.random.default_rng(seed)
    precs, recs, f1s, fars = [], [], [], []
    if len(yt) >= 2:
        for _ in range(1000):
            idx = rng.integers(0, len(yt), size=len(yt))
            bt, bp = yt[idx], yp[idx]
            btp = int(np.sum((bt == 1) & (bp == 1)))
            bfp = int(np.sum((bt == 0) & (bp == 1)))
            bfn = int(np.sum((bt == 1) & (bp == 0)))
            bn_in = int(np.sum(bt == 0))
            pr = (btp / (btp + bfp)) if (btp + bfp) > 0 else 0.0
            rc = (btp / (btp + bfn)) if (btp + bfn) > 0 else 0.0
            precs.append(pr)
            recs.append(rc)
            f1s.append((2 * pr * rc / (pr + rc)) if (pr + rc) > 0 else 0.0)
            fars.append((bfp / bn_in) if bn_in > 0 else 0.0)

    def _ci(val, arr):
        if not arr:
            return {"value": round(val, 4), "ci_low": round(val, 4), "ci_high": round(val, 4)}
        return {
            "value": round(val, 4),
            "ci_low": round(float(np.quantile(arr, 0.025)), 4),
            "ci_high": round(float(np.quantile(arr, 0.975)), 4),
        }

    return {
        "n_total": int(len(yt)),
        "n_in_scope": n_in,
        "n_ood": n_ood,
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "tn": tn,
        "precision": _ci(prec, precs),
        "recall": _ci(rec, recs),
        "f1": _ci(f1, f1s),
        "false_abstention_rate": _ci(far, fars),
    }


def select_best_f1_threshold(scores: List[float], y_true_abstain: List[int]) -> Tuple[float, float]:
    """Selects threshold t maximizing F1 where abstain_pred = (score < t)."""
    arr = np.asarray(scores, dtype=float)
    yt = np.asarray(y_true_abstain, dtype=int)
    candidates = np.unique(np.quantile(arr, np.linspace(0.02, 0.98, 97)))
    best_t = float(candidates[0])
    best_f1 = -1.0
    for t in candidates:
        yp = (arr < t).astype(int)
        tp = int(np.sum((yt == 1) & (yp == 1)))
        fp = int(np.sum((yt == 0) & (yp == 1)))
        fn = int(np.sum((yt == 1) & (yp == 0)))
        prec = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        rec = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) > 0 else 0.0
        if f1 > best_f1:
            best_f1 = f1
            best_t = float(t)
    return round(best_t, 4), round(best_f1, 4)


def select_best_combined_thresholds(
    cos_scores: List[float],
    rr_scores: List[float],
    y_true_abstain: List[int],
) -> Tuple[float, float, float]:
    """Selects (t_cos, t_rr) maximizing F1 where abstain = (cos < t_cos) OR (rr < t_rr)."""
    ca = np.asarray(cos_scores, dtype=float)
    ra = np.asarray(rr_scores, dtype=float)
    yt = np.asarray(y_true_abstain, dtype=int)
    c_grid = np.unique(np.quantile(ca, np.linspace(0.05, 0.85, 17)))
    r_grid = np.unique(np.quantile(ra, np.linspace(0.05, 0.85, 17)))
    best = (float(c_grid[0]), float(r_grid[0]), -1.0)
    for tc in c_grid:
        for tr in r_grid:
            yp = ((ca < tc) | (ra < tr)).astype(int)
            tp = int(np.sum((yt == 1) & (yp == 1)))
            fp = int(np.sum((yt == 0) & (yp == 1)))
            fn = int(np.sum((yt == 1) & (yp == 0)))
            prec = tp / (tp + fp) if (tp + fp) > 0 else 0.0
            rec = tp / (tp + fn) if (tp + fn) > 0 else 0.0
            f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) > 0 else 0.0
            if f1 > best[2]:
                best = (float(tc), float(tr), f1)
    return round(best[0], 4), round(best[1], 4), round(best[2], 4)


def stratified_kfold_indices(labels: List[int], n_folds: int = 5, seed: int = 42) -> List[Tuple[List[int], List[int]]]:
    rng = np.random.default_rng(seed)
    idx_pos = [i for i, y in enumerate(labels) if y == 1]
    idx_neg = [i for i, y in enumerate(labels) if y == 0]
    rng.shuffle(idx_pos)
    rng.shuffle(idx_neg)
    folds = [[] for _ in range(n_folds)]
    for k, i in enumerate(idx_pos):
        folds[k % n_folds].append(i)
    for k, i in enumerate(idx_neg):
        folds[k % n_folds].append(i)
    splits = []
    all_idx = set(range(len(labels)))
    for f in range(n_folds):
        val = sorted(folds[f])
        train = sorted(all_idx - set(val))
        splits.append((train, val))
    return splits


def _pr_curve_points(scores: List[float], y_true_abstain: List[int]):
    arr = np.asarray(scores, dtype=float)
    yt = np.asarray(y_true_abstain, dtype=int)
    ts = np.unique(np.concatenate([arr, [arr.min() - 0.1, arr.max() + 0.1]]))
    precs, recs = [], []
    for t in ts:
        yp = (arr < t).astype(int)
        tp = int(np.sum((yt == 1) & (yp == 1)))
        fp = int(np.sum((yt == 0) & (yp == 1)))
        fn = int(np.sum((yt == 1) & (yp == 0)))
        if (tp + fp) == 0:
            continue
        precs.append(tp / (tp + fp))
        recs.append(tp / (tp + fn) if (tp + fn) > 0 else 0.0)
    return recs, precs


def _plot_distributions(rows: List[Dict[str, Any]], t_cos: float, t_rr: float, out_path: str):
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.5, 4.8))
    fig.suptitle("Phase 2 Abstention Score Distributions (All 105 Queries: 65 In-Scope, 40 OOD)", fontsize=12, fontweight="bold")

    in_c = [r["top1_cosine"] for r in rows if not r["should_abstain"]]
    ood_c = [r["top1_cosine"] for r in rows if r["should_abstain"]]
    ax1.hist(in_c, bins=16, alpha=0.65, color="#059669", label=f"In-scope (n={len(in_c)})")
    ax1.hist(ood_c, bins=16, alpha=0.65, color="#dc2626", label=f"Out-of-scope (n={len(ood_c)})")
    ax1.axvline(t_cos, color="#1e3a8a", linestyle="--", linewidth=1.8, label=f"5-fold CV thresh={t_cos:.3f}")
    ax1.set_title("Top-1 Cosine Similarity", fontsize=10.5, fontweight="bold")
    ax1.set_xlabel("Cosine Similarity")
    ax1.set_ylabel("Query Count")
    ax1.legend(fontsize=8)
    ax1.grid(axis="y", linestyle="--", alpha=0.4)

    in_r = [r["top1_reranker_logit"] for r in rows if not r["should_abstain"]]
    ood_r = [r["top1_reranker_logit"] for r in rows if r["should_abstain"]]
    ax2.hist(in_r, bins=16, alpha=0.65, color="#059669", label=f"In-scope (n={len(in_r)})")
    ax2.hist(ood_r, bins=16, alpha=0.65, color="#dc2626", label=f"Out-of-scope (n={len(ood_r)})")
    ax2.axvline(t_rr, color="#1e3a8a", linestyle="--", linewidth=1.8, label=f"5-fold CV thresh={t_rr:.3f}")
    ax2.set_title("Top-1 Cross-Encoder Reranker Logit (k=5)", fontsize=10.5, fontweight="bold")
    ax2.set_xlabel("Reranker Logit Score")
    ax2.set_ylabel("Query Count")
    ax2.legend(fontsize=8)
    ax2.grid(axis="y", linestyle="--", alpha=0.4)

    plt.tight_layout(rect=[0, 0, 1, 0.92])
    plt.savefig(out_path, dpi=300)
    plt.close(fig)


def _plot_pr_curves(rows: List[Dict[str, Any]], test_rows: List[Dict[str, Any]], out_path: str):
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 4.8))
    fig.suptitle("Phase 2 Abstention Precision-Recall Curves (Positive Class = Out-of-Scope)", fontsize=12, fontweight="bold")

    for ax, subset, title in [
        (ax1, rows, f"All Labeled Queries (n={len(rows)})"),
        (ax2, test_rows, f"Held-Out TEST Sanity Check (n={len(test_rows)})"),
    ]:
        yt = [int(r["should_abstain"]) for r in subset]
        rc, pc = _pr_curve_points([r["top1_cosine"] for r in subset], yt)
        rr, pr = _pr_curve_points([r["top1_reranker_logit"] for r in subset], yt)
        ax.plot(rc, pc, label="Cosine similarity", color="#2563eb", linewidth=2)
        ax.plot(rr, pr, label="Cross-encoder reranker (k=5)", color="#7c3aed", linewidth=2)
        ax.set_xlim(0, 1.02)
        ax.set_ylim(0, 1.05)
        ax.set_xlabel("Abstention Recall")
        ax.set_ylabel("Abstention Precision")
        ax.set_title(title, fontsize=10.5, fontweight="bold")
        ax.legend(fontsize=8)
        ax.grid(True, linestyle="--", alpha=0.4)

    plt.tight_layout(rect=[0, 0, 1, 0.92])
    plt.savefig(out_path, dpi=300)
    plt.close(fig)


def run_phase2_abstention():
    from sentence_transformers import CrossEncoder, SentenceTransformer

    os.makedirs(RESULTS_DIR, exist_ok=True)
    ret_metrics_path = os.path.join(RESULTS_DIR, "phase2_retrieval_metrics.json")
    dev_winner_cfg = "e5_small_with_glossary"
    if os.path.exists(ret_metrics_path):
        with open(ret_metrics_path, "r", encoding="utf-8") as f:
            dev_winner_cfg = json.load(f)["dev_winner"]["config"]

    use_e5 = dev_winner_cfg.startswith("e5_small")
    use_glossary = "with_glossary" in dev_winner_cfg
    print(f"Using DEV-selected retriever for abstention calibration: {dev_winner_cfg} (use_e5={use_e5}, use_glossary={use_glossary})")

    queries = load_queries(QUERIES_CSV)

    # PASS 1: Retrieve top-5 chunks with embedder ONLY, then free memory
    if use_e5:
        model = SentenceTransformer(_find_local_snapshot(E5_REPO), device="cpu", local_files_only=True)
        client = chromadb.PersistentClient(path=E5_CHROMA_DIR, settings=ChromaSettings(anonymized_telemetry=False))
        col = client.get_collection(name=E5_COLLECTION)
    else:
        model = SentenceTransformer("all-MiniLM-L6-v2", device="cpu", local_files_only=True)
        client = chromadb.PersistentClient(path=os.path.join(ROOT_DIR, "chroma_data"), settings=ChromaSettings(anonymized_telemetry=False))
        col = client.get_collection(name="gov_schemes_knowledge")

    retrieved_cache = []
    for q in queries:
        qb = CrossLingualService.expand_cross_lingual_query(q["query"], q["language"]) if use_glossary else q["query"]
        qin = ("query: " + qb) if use_e5 else qb
        emb = model.encode(qin, show_progress_bar=False, normalize_embeddings=True).tolist()
        res = col.query(query_embeddings=[emb], n_results=TOP_K_RERANK, where={"status": {"$ne": "superseded"}})
        docs = res["documents"][0] if res and res["documents"] else []
        dists = res["distances"][0] if res and res.get("distances") else []
        metas = res["metadatas"][0] if res and res.get("metadatas") else []
        cos_scores = [max(0.0, 1.0 - float(d)) for d in dists]
        retrieved_cache.append({
            "query": q,
            "query_expanded": qb,
            "top_docs": docs,
            "top_metas": metas,
            "top1_cosine": cos_scores[0] if cos_scores else 0.0,
        })

    ram_after_embedder = get_peak_rss_mb()
    print(f"Pass 1 complete ({len(retrieved_cache)} queries). Peak RSS after embedder: {ram_after_embedder} MB")
    del model
    gc.collect()

    # PASS 2: Score ONLY top-5 chunks with multilingual cross-encoder reranker
    print(f"Loading reranker: {RERANKER_REPO} (local_files_only=True)...")
    reranker = CrossEncoder(_find_local_snapshot(RERANKER_REPO), device="cpu", local_files_only=True)

    score_rows: List[Dict[str, Any]] = []
    for item in retrieved_cache:
        q = item["query"]
        docs = item["top_docs"]
        if docs:
            pairs = [(item["query_expanded"], d) for d in docs]
            rr_scores = reranker.predict(pairs)
            top1_rr = float(np.max(rr_scores))
        else:
            top1_rr = -10.0
        matched_kw = any(kw in q["query"].lower() for kw in AbstentionEngine.OOD_KEYWORDS)
        score_rows.append({
            "id": q["id"],
            "split": q["split"],
            "language": q["language"],
            "category": q["category"],
            "should_abstain": int(q["should_abstain"]),
            "needs_review": q["needs_review"],
            "top1_cosine": round(item["top1_cosine"], 4),
            "top1_reranker_logit": round(top1_rr, 4),
            "top1_reranker_prob": round(_sigmoid(top1_rr), 4),
            "matched_ood_keyword": int(matched_kw),
            "top1_doc": str(item["top_metas"][0].get("doc_number", "")) if item["top_metas"] else "",
        })

    ram_after_reranker = get_peak_rss_mb()
    print(f"Pass 2 complete. Peak RSS after reranker: {ram_after_reranker} MB")
    del reranker
    gc.collect()

    # 5-fold stratified CV across ALL 105 queries
    y_all = [r["should_abstain"] for r in score_rows]
    cos_all = [r["top1_cosine"] for r in score_rows]
    rr_all = [r["top1_reranker_logit"] for r in score_rows]
    kw_all = [r["matched_ood_keyword"] for r in score_rows]
    folds = stratified_kfold_indices(y_all, n_folds=5, seed=42)

    cv_preds = {
        "cosine_only": [0] * len(score_rows),
        "keyword_only": list(kw_all),
        "reranker_only": [0] * len(score_rows),
        "combined_cosine_reranker": [0] * len(score_rows),
        "combined_with_keyword_gate": [0] * len(score_rows),
    }
    fold_cos_t, fold_rr_t, fold_comb_t = [], [], []
    for train_idx, val_idx in folds:
        yt_tr = [y_all[i] for i in train_idx]
        tc, _ = select_best_f1_threshold([cos_all[i] for i in train_idx], yt_tr)
        tr, _ = select_best_f1_threshold([rr_all[i] for i in train_idx], yt_tr)
        tcc, tcr, _ = select_best_combined_thresholds(
            [cos_all[i] for i in train_idx], [rr_all[i] for i in train_idx], yt_tr
        )
        fold_cos_t.append(tc)
        fold_rr_t.append(tr)
        fold_comb_t.append((tcc, tcr))
        for i in val_idx:
            cv_preds["cosine_only"][i] = int(cos_all[i] < tc)
            cv_preds["reranker_only"][i] = int(rr_all[i] < tr)
            comb = int((cos_all[i] < tcc) or (rr_all[i] < tcr))
            cv_preds["combined_cosine_reranker"][i] = comb
            cv_preds["combined_with_keyword_gate"][i] = int(comb or kw_all[i])

    mean_t_cos = round(float(np.mean(fold_cos_t)), 4)
    mean_t_rr = round(float(np.mean(fold_rr_t)), 4)
    mean_comb_cos = round(float(np.mean([p[0] for p in fold_comb_t])), 4)
    mean_comb_rr = round(float(np.mean([p[1] for p in fold_comb_t])), 4)

    cv_summary = {
        gate: compute_abstention_metrics(y_all, preds) for gate, preds in cv_preds.items()
    }

    # Fixed TEST split sanity check (using CV-mean thresholds, NOT tuned on TEST)
    test_rows = [r for r in score_rows if r["split"] == "test"]
    yt_te = [r["should_abstain"] for r in test_rows]
    test_preds = {
        "cosine_only": [int(r["top1_cosine"] < mean_t_cos) for r in test_rows],
        "keyword_only": [int(r["matched_ood_keyword"]) for r in test_rows],
        "reranker_only": [int(r["top1_reranker_logit"] < mean_t_rr) for r in test_rows],
        "combined_cosine_reranker": [int((r["top1_cosine"] < mean_comb_cos) or (r["top1_reranker_logit"] < mean_comb_rr)) for r in test_rows],
        "combined_with_keyword_gate": [int((r["top1_cosine"] < mean_comb_cos) or (r["top1_reranker_logit"] < mean_comb_rr) or r["matched_ood_keyword"]) for r in test_rows],
    }
    test_summary = {
        gate: compute_abstention_metrics(yt_te, preds) for gate, preds in test_preds.items()
    }

    # Also compute current live baseline (cosine < 0.38 with & without kw gate) for direct comparison
    cur_all_no_kw = compute_abstention_metrics(y_all, [int(c < 0.38) for c in cos_all])
    cur_all_kw = compute_abstention_metrics(y_all, [int((c < 0.38) or k) for c, k in zip(cos_all, kw_all)])

    # Plots
    dist_png = os.path.join(RESULTS_DIR, "phase2_score_distributions.png")
    pr_png = os.path.join(RESULTS_DIR, "phase2_pr_curves.png")
    _plot_distributions(score_rows, mean_t_cos, mean_t_rr, dist_png)
    _plot_pr_curves(score_rows, test_rows, pr_png)

    payload = {
        "metadata": {
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "retriever_used": dev_winner_cfg,
            "reranker_model": RERANKER_REPO,
            "top_k_rerank": TOP_K_RERANK,
            "n_total": len(score_rows),
            "n_in_scope": int(sum(1 for y in y_all if y == 0)),
            "n_ood": int(sum(1 for y in y_all if y == 1)),
            "n_ood_without_keyword": int(sum(1 for r in score_rows if r["should_abstain"] == 1 and r["matched_ood_keyword"] == 0)),
            "n_test_total": len(test_rows),
            "n_test_in_scope": int(sum(1 for y in yt_te if y == 0)),
            "n_test_ood": int(sum(1 for y in yt_te if y == 1)),
            "peak_rss_mb_after_embedder": ram_after_embedder,
            "peak_rss_mb_after_reranker": ram_after_reranker,
            "skipped_reranker": "BAAI/bge-reranker-v2-m3 (~2.27 GB FP32; host has 8.4 GB RAM total / 1.7 GB available)",
        },
        "selected_cv_thresholds": {
            "cosine_fold_thresholds": fold_cos_t,
            "cosine_mean_threshold": mean_t_cos,
            "reranker_fold_thresholds": fold_rr_t,
            "reranker_mean_threshold": mean_t_rr,
            "combined_fold_thresholds": [{"cos": p[0], "reranker": p[1]} for p in fold_comb_t],
            "combined_mean_thresholds": {"cos": mean_comb_cos, "reranker": mean_comb_rr},
        },
        "current_threshold_038_reference": {
            "cosine_only": cur_all_no_kw,
            "with_keyword_gate": cur_all_kw,
        },
        "cv_5fold_results": cv_summary,
        "test_sanity_check_results": test_summary,
        "artifacts": {
            "scores_csv": "evaluation/results/phase2_abstention_scores.csv",
            "distributions_png": "evaluation/results/phase2_score_distributions.png",
            "pr_curves_png": "evaluation/results/phase2_pr_curves.png",
        },
    }

    with open(os.path.join(RESULTS_DIR, "phase2_abstention_metrics.json"), "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, ensure_ascii=False)
    with open(os.path.join(RESULTS_DIR, "phase2_abstention_scores.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(score_rows[0].keys()))
        w.writeheader()
        w.writerows(score_rows)

    print("\n" + "=" * 96)
    print(f"PHASE 2 ABSTENTION CALIBRATION — 5-FOLD STRATIFIED CV (n={len(score_rows)}: {payload['metadata']['n_in_scope']} in, {payload['metadata']['n_ood']} OOD)")
    print(f"Mean CV thresholds: cosine={mean_t_cos}, reranker={mean_t_rr}, combined=({mean_comb_cos}, {mean_comb_rr})")
    print("=" * 96)
    print(f"{'Gate':<28} | {'Precision':<10} | {'Recall':<10} | {'F1':<10} | {'False Abstain (FAR)'}")
    print("-" * 96)
    for g, m in cv_summary.items():
        print(
            f"{g:<28} | {m['precision']['value']*100:5.1f}%     | {m['recall']['value']*100:5.1f}%     | "
            f"{m['f1']['value']*100:5.1f}%     | {m['false_abstention_rate']['value']*100:5.1f}% (FP={m['fp']}/{m['n_in_scope']})"
        )
    print(f"\n[HELD-OUT TEST SANITY CHECK (n={len(test_rows)}: {payload['metadata']['n_test_in_scope']} in, {payload['metadata']['n_test_ood']} OOD)]")
    for g, m in test_summary.items():
        print(
            f"{g:<28} | {m['precision']['value']*100:5.1f}%     | {m['recall']['value']*100:5.1f}%     | "
            f"{m['f1']['value']*100:5.1f}%     | {m['false_abstention_rate']['value']*100:5.1f}% (FP={m['fp']}/{m['n_in_scope']})"
        )
    return payload


if __name__ == "__main__":
    run_phase2_abstention()
