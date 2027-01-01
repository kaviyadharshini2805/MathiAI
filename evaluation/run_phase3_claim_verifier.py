"""
Evaluates 3 claim verifiers (cosine E5, neural NLI, hybrid) on evaluation/claims_labeled.csv.
- Uses separate subprocesses for embedder vs NLI to stay within limited RAM and measures peak RSS.
- Uses `human_label` when ALL rows have been labeled; otherwise runs on `suggested_label` and
  saves strictly as `evaluation/results/phase3_claim_verifier_smoke.json` labeled PROVISIONAL.
- Strict NLI label map: entailment -> supported, contradiction -> contradicted, neutral -> unsupported.
- Tunes ONLY score cut-offs on DEV; evaluates on TEST; reports Tamil separately from EN and HI.
"""
import csv
import ctypes
import ctypes.wintypes as wt
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from typing import Any, Dict, List

import numpy as np

os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
BACKEND_DIR = os.path.join(ROOT_DIR, "backend")
RESULTS_DIR = os.path.join(ROOT_DIR, "evaluation", "results")
CLAIMS_CSV = os.path.join(ROOT_DIR, "evaluation", "claims_labeled.csv")
CLASSES = ["supported", "unsupported", "contradicted"]


def get_peak_rss_mb() -> float:
    try:
        class PMC(ctypes.Structure):
            _fields_ = [
                ("cb", wt.DWORD), ("PageFaultCount", wt.DWORD),
                ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t),
            ]
        k32 = ctypes.windll.kernel32
        k32.GetCurrentProcess.restype = wt.HANDLE
        psapi = ctypes.windll.psapi
        psapi.GetProcessMemoryInfo.argtypes = [wt.HANDLE, ctypes.POINTER(PMC), wt.DWORD]
        psapi.GetProcessMemoryInfo.restype = wt.BOOL
        pmc = PMC(); pmc.cb = ctypes.sizeof(pmc)
        if psapi.GetProcessMemoryInfo(k32.GetCurrentProcess(), ctypes.byref(pmc), pmc.cb):
            return round(pmc.PeakWorkingSetSize / (1024 * 1024), 1)
    except Exception:
        pass
    return -1.0


def _load_claims():
    with open(CLAIMS_CSV, "r", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    all_human = all(r["human_label"].strip() != "" for r in rows)
    label_col = "human_label" if all_human else "suggested_label"
    for r in rows:
        r["label"] = r[label_col].strip().lower()
    return rows, label_col, (not all_human)


def _collapse_label(pred: str) -> str:
    return "unsupported" if pred == "partially_supported" else pred


def _metrics_and_cm(y_true: List[str], y_pred: List[str]) -> Dict[str, Any]:
    yt = [str(y) for y in y_true]
    yp = [_collapse_label(str(p)) for p in y_pred]
    cm = {t: {p: 0 for p in CLASSES} for t in CLASSES}
    for t, p in zip(yt, yp):
        if t in cm and p in cm[t]:
            cm[t][p] += 1
    per_class = {}
    f1s = []
    for c in CLASSES:
        tp = cm[c][c]
        fp = sum(cm[t][c] for t in CLASSES if t != c)
        fn = sum(cm[c][p] for p in CLASSES if p != c)
        prec = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        rec = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f1 = 2 * prec * rec / (prec + rec) if (prec + rec) > 0 else 0.0
        f1s.append(f1)
        per_class[c] = {
            "support": int(tp + fn),
            "precision": round(prec, 4),
            "recall": round(rec, 4),
            "f1": round(f1, 4),
        }
    acc = sum(cm[c][c] for c in CLASSES) / len(yt) if yt else 0.0
    return {
        "n": len(yt),
        "accuracy": round(acc, 4),
        "macro_f1": round(float(np.mean(f1s)), 4),
        "per_class": per_class,
        "confusion_matrix": cm,
    }


def _worker_cosine_e5(out_path: str):
    sys.path.insert(0, BACKEND_DIR)
    from sentence_transformers import SentenceTransformer
    from app.services.vector_store.embedder import format_e5_passages, format_e5_query, resolve_local_model_path
    from app.services.reasoning.nli_verifier import CosineClaimVerifier

    rows, _, _ = _load_claims()
    model_name = "intfloat/multilingual-e5-small"
    model = SentenceTransformer(resolve_local_model_path(model_name), device="cpu", local_files_only=True)
    c_embs = model.encode([format_e5_query(r["claim"], model_name) for r in rows], show_progress_bar=False, normalize_embeddings=True)
    e_embs = model.encode(format_e5_passages([r["evidence_passage"] for r in rows], model_name), show_progress_bar=False, normalize_embeddings=True)
    scores = []
    for r, ce, ee in zip(rows, c_embs, e_embs):
        sim = float(np.dot(ce, ee))
        c_nums = CosineClaimVerifier._extract_numbers(r["claim"])
        e_nums = CosineClaimVerifier._extract_numbers(r["evidence_passage"])
        num_ok = (not c_nums) or c_nums.issubset(e_nums)
        has_neg = CosineClaimVerifier._detect_negation_conflict(r["claim"], r["evidence_passage"])
        scores.append({"id": r["id"], "cos": round(sim, 4), "nums_ok": num_ok, "has_neg": has_neg, "c_nums_empty": len(c_nums) == 0})
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump({"peak_rss_mb": get_peak_rss_mb(), "scores": scores}, f)


def _worker_nli(out_path: str):
    sys.path.insert(0, BACKEND_DIR)
    from app.services.reasoning.nli_verifier import NeuralNLIVerifier

    rows, _, _ = _load_claims()
    verifier = NeuralNLIVerifier()
    verifier._lazy_load()
    scores = []
    for r in rows:
        probs = verifier.score_pair(r["evidence_passage"], r["claim"])
        scores.append({"id": r["id"], "probs": {k: round(v, 4) for k, v in probs.items()}})
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump({"peak_rss_mb": get_peak_rss_mb(), "scores": scores}, f)


def _run_all():
    os.makedirs(RESULTS_DIR, exist_ok=True)
    rows, label_col, is_provisional = _load_claims()

    tmp_cos = os.path.join(RESULTS_DIR, "_tmp_cos_e5_scores.json")
    tmp_nli = os.path.join(RESULTS_DIR, "_tmp_nli_scores.json")
    subprocess.run([sys.executable, __file__, "--worker-cos", tmp_cos], check=True)
    subprocess.run([sys.executable, __file__, "--worker-nli", tmp_nli], check=True)

    cos_blob = json.load(open(tmp_cos, encoding="utf-8"))
    nli_blob = json.load(open(tmp_nli, encoding="utf-8"))
    os.remove(tmp_cos)
    os.remove(tmp_nli)

    cos_map = {x["id"]: x for x in cos_blob["scores"]}
    nli_map = {x["id"]: x["probs"] for x in nli_blob["scores"]}

    dev_idx = [i for i, r in enumerate(rows) if r["split"] == "dev"]
    test_idx = [i for i, r in enumerate(rows) if r["split"] == "test"]
    y_all = [r["label"] for r in rows]

    # Tune cosine cut-off strictly on DEV (macro F1)
    best_cos_t = (0.84, -1.0)
    for tc in np.linspace(0.74, 0.92, 37):
        preds = []
        for i in dev_idx:
            cs = cos_map[rows[i]["id"]]
            if cs["has_neg"]:
                preds.append("contradicted")
            elif cs["nums_ok"] and cs["cos"] >= tc:
                preds.append("supported")
            else:
                preds.append("unsupported")
        mf1 = _metrics_and_cm([y_all[i] for i in dev_idx], preds)["macro_f1"]
        if mf1 > best_cos_t[1]:
            best_cos_t = (round(float(tc), 4), mf1)

    # Tune ONLY NLI score cut-offs strictly on DEV (entail_cutoff, contra_cutoff)
    best_nli_t = (0.50, 0.50, -1.0)
    for ec in np.linspace(0.30, 0.80, 11):
        for cc in np.linspace(0.30, 0.80, 11):
            preds = []
            for i in dev_idx:
                pr = nli_map[rows[i]["id"]]
                pe, pc = pr.get("entailment", 0.0), pr.get("contradiction", 0.0)
                if pc >= cc and pc >= pe:
                    preds.append("contradicted")
                elif pe >= ec and pe > pc:
                    preds.append("supported")
                else:
                    preds.append("unsupported")
            mf1 = _metrics_and_cm([y_all[i] for i in dev_idx], preds)["macro_f1"]
            if mf1 > best_nli_t[2]:
                best_nli_t = (round(float(ec), 4), round(float(cc), 4), mf1)

    def predict_all(mode: str) -> List[str]:
        tc = best_cos_t[0]
        ec, cc = best_nli_t[0], best_nli_t[1]
        out = []
        for r in rows:
            cs = cos_map[r["id"]]
            pr = nli_map[r["id"]]
            pe, pc = pr.get("entailment", 0.0), pr.get("contradiction", 0.0)
            if mode == "cosine_e5":
                if cs["has_neg"]:
                    out.append("contradicted")
                elif cs["nums_ok"] and cs["cos"] >= tc:
                    out.append("supported")
                else:
                    out.append("unsupported")
            elif mode == "nli":
                if pc >= cc and pc >= pe:
                    out.append("contradicted")
                elif pe >= ec and pe > pc:
                    out.append("supported")
                else:
                    out.append("unsupported")
            else:  # hybrid: NLI + numeric-mismatch guardrail
                if pc >= cc and pc >= pe:
                    out.append("contradicted")
                elif pe >= ec and pe > pc:
                    out.append("supported" if cs["nums_ok"] else "unsupported")
                else:
                    out.append("unsupported")
        return out

    results = {}
    for mode in ("cosine_e5", "nli", "hybrid"):
        preds = predict_all(mode)
        results[mode] = {
            "dev": _metrics_and_cm([y_all[i] for i in dev_idx], [preds[i] for i in dev_idx]),
            "test": _metrics_and_cm([y_all[i] for i in test_idx], [preds[i] for i in test_idx]),
            "test_by_language": {
                lang: _metrics_and_cm(
                    [y_all[i] for i in test_idx if rows[i]["language"] == lang],
                    [preds[i] for i in test_idx if rows[i]["language"] == lang],
                )
                for lang in ("en", "ta", "hi")
            },
            "all_by_language": {
                lang: _metrics_and_cm(
                    [y_all[i] for i in range(len(rows)) if rows[i]["language"] == lang],
                    [preds[i] for i in range(len(rows)) if rows[i]["language"] == lang],
                )
                for lang in ("en", "ta", "hi")
            },
        }

    out_name = "phase3_claim_verifier_smoke.json" if is_provisional else "phase3_claim_verifier_metrics.json"
    out_path = os.path.join(RESULTS_DIR, out_name)
    payload = {
        "status": "PROVISIONAL — evaluated on suggested_label, NOT human_label; do NOT cite as results." if is_provisional else "FINAL — evaluated on human_label.",
        "label_column_used": label_col,
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "dev_tuned_cutoffs": {
            "cosine_e5_supported_cutoff": best_cos_t[0],
            "nli_entail_cutoff": best_nli_t[0],
            "nli_contra_cutoff": best_nli_t[1],
            "nli_mapping": "entailment=supported, contradiction=contradicted, neutral=unsupported",
        },
        "peak_rss_mb_separate_processes": {
            "cosine_e5_process": cos_blob["peak_rss_mb"],
            "nli_process": nli_blob["peak_rss_mb"],
        },
        "results": results,
    }
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, ensure_ascii=False)
    print(f"Saved {out_path} ({payload['status']})")


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--worker-cos":
        _worker_cosine_e5(sys.argv[2])
    elif len(sys.argv) == 3 and sys.argv[1] == "--worker-nli":
        _worker_nli(sys.argv[2])
    else:
        _run_all()
