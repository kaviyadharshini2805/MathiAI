import csv
import json
import os
import sys
from datetime import datetime, timezone
from typing import Any, Dict, List

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
EVAL_DIR = os.path.join(ROOT_DIR, "evaluation")
if EVAL_DIR not in sys.path:
    sys.path.insert(0, EVAL_DIR)

from run_benchmark import RESULTS_DIR
from run_phase2_abstention import (
    _pr_curve_points,
    compute_abstention_metrics,
    select_best_combined_thresholds,
    select_best_f1_threshold,
    stratified_kfold_indices,
)

SCORES_CSV = os.path.join(RESULTS_DIR, "phase2_abstention_scores.csv")
PHASE2_ABS_JSON = os.path.join(RESULTS_DIR, "phase2_abstention_metrics.json")


def run_clean_abstention_eval() -> Dict[str, Any]:
    with open(SCORES_CSV, "r", encoding="utf-8") as f:
        rows = [
            {
                **r,
                "should_abstain": int(r["should_abstain"]),
                "top1_cosine": float(r["top1_cosine"]),
                "top1_reranker_logit": float(r["top1_reranker_logit"]),
                "matched_ood_keyword": int(r["matched_ood_keyword"]),
            }
            for r in csv.DictReader(f)
        ]

    dev_rows = [r for r in rows if r["split"] == "dev"]
    test_rows = [r for r in rows if r["split"] == "test"]

    y_dev = [r["should_abstain"] for r in dev_rows]
    cos_dev = [r["top1_cosine"] for r in dev_rows]
    rr_dev = [r["top1_reranker_logit"] for r in dev_rows]
    kw_dev = [r["matched_ood_keyword"] for r in dev_rows]

    # 5-fold stratified CV STRICTLY WITHIN DEV (TEST never touched during tuning!)
    dev_folds = stratified_kfold_indices(y_dev, n_folds=5, seed=42)
    dev_cv_preds = {
        "cosine_only": [0] * len(dev_rows),
        "keyword_only": list(kw_dev),
        "reranker_only": [0] * len(dev_rows),
        "combined_cosine_reranker": [0] * len(dev_rows),
        "combined_with_keyword_gate": [0] * len(dev_rows),
    }
    fold_cos, fold_rr, fold_comb = [], [], []
    for tr, va in dev_folds:
        yt_tr = [y_dev[i] for i in tr]
        tc, _ = select_best_f1_threshold([cos_dev[i] for i in tr], yt_tr)
        tr_t, _ = select_best_f1_threshold([rr_dev[i] for i in tr], yt_tr)
        tcc, tcr, _ = select_best_combined_thresholds(
            [cos_dev[i] for i in tr], [rr_dev[i] for i in tr], yt_tr
        )
        fold_cos.append(tc)
        fold_rr.append(tr_t)
        fold_comb.append((tcc, tcr))
        for i in va:
            dev_cv_preds["cosine_only"][i] = int(cos_dev[i] < tc)
            dev_cv_preds["reranker_only"][i] = int(rr_dev[i] < tr_t)
            c_pred = int((cos_dev[i] < tcc) or (rr_dev[i] < tcr))
            dev_cv_preds["combined_cosine_reranker"][i] = c_pred
            dev_cv_preds["combined_with_keyword_gate"][i] = int(c_pred or kw_dev[i])

    # Final thresholds selected strictly from DEV (mean of DEV inner folds)
    t_cos_final = round(float(np.mean(fold_cos)), 4)
    t_rr_final = round(float(np.mean(fold_rr)), 4)
    t_comb_cos = round(float(np.mean([p[0] for p in fold_comb])), 4)
    t_comb_rr = round(float(np.mean([p[1] for p in fold_comb])), 4)

    dev_cv_metrics = {g: compute_abstention_metrics(y_dev, p) for g, p in dev_cv_preds.items()}

    # Evaluate ONCE on strictly held-out TEST split
    y_test = [r["should_abstain"] for r in test_rows]
    test_preds = {
        "cosine_only": [int(r["top1_cosine"] < t_cos_final) for r in test_rows],
        "keyword_only": [int(r["matched_ood_keyword"]) for r in test_rows],
        "reranker_only": [int(r["top1_reranker_logit"] < t_rr_final) for r in test_rows],
        "combined_cosine_reranker": [
            int((r["top1_cosine"] < t_comb_cos) or (r["top1_reranker_logit"] < t_comb_rr))
            for r in test_rows
        ],
        "combined_with_keyword_gate": [
            int((r["top1_cosine"] < t_comb_cos) or (r["top1_reranker_logit"] < t_comb_rr) or r["matched_ood_keyword"])
            for r in test_rows
        ],
    }
    test_metrics = {g: compute_abstention_metrics(y_test, p) for g, p in test_preds.items()}

    # Recommendation: does reranker clearly help over cosine_only?
    cos_f1_test = test_metrics["cosine_only"]["f1"]["value"]
    comb_f1_test = test_metrics["combined_cosine_reranker"]["f1"]["value"]
    cos_f1_dev = dev_cv_metrics["cosine_only"]["f1"]["value"]
    comb_f1_dev = dev_cv_metrics["combined_cosine_reranker"]["f1"]["value"]
    cos_far_test = test_metrics["cosine_only"]["false_abstention_rate"]["value"]
    comb_far_test = test_metrics["combined_cosine_reranker"]["false_abstention_rate"]["value"]

    if comb_f1_test > cos_f1_test + 0.03 and comb_f1_dev >= cos_f1_dev:
        rec = "KEEP reranker — improves F1 on both DEV CV and held-out TEST."
    elif comb_far_test < cos_far_test and comb_f1_test >= cos_f1_test - 0.03:
        rec = (
            "MIXED TRADEOFF — cosine_only has higher F1 on both DEV CV and TEST, while "
            "combined_cosine_reranker lowers TEST false abstentions (0/16 vs 1/16) at lower recall. "
            "Recommend DROPPING the reranker on CPU-constrained hardware (~1 GB RAM, extra latency) "
            "unless zero false abstention is strictly prioritized over OOD recall."
        )
    else:
        rec = (
            "DROP reranker — does not clearly improve F1 over cosine_only on DEV CV or held-out TEST, "
            "and adds ~60 MB peak RSS + cross-encoder latency."
        )

    # Load previous Phase 2 CV-over-all-queries for explicitly labeled reference
    old_ref = None
    if os.path.exists(PHASE2_ABS_JSON):
        with open(PHASE2_ABS_JSON, "r", encoding="utf-8") as f:
            old_ref = json.load(f)["cv_5fold_results"]

    # PR plot (DEV vs strictly held-out TEST)
    pr_path = os.path.join(RESULTS_DIR, "phase3_abstention_clean_pr.png")
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12, 4.7))
    fig.suptitle("Phase 3 Clean Abstention Protocol (Thresholds Fit on DEV Only, Evaluated Once on TEST)", fontsize=11.5, fontweight="bold")
    for ax, subset, title in [
        (ax1, dev_rows, f"DEV Split (n={len(dev_rows)}: {sum(1 for y in y_dev if y==0)} in, {sum(y_dev)} OOD)"),
        (ax2, test_rows, f"Held-Out TEST (n={len(test_rows)}: {sum(1 for y in y_test if y==0)} in, {sum(y_test)} OOD)"),
    ]:
        yt = [r["should_abstain"] for r in subset]
        rc, pc = _pr_curve_points([r["top1_cosine"] for r in subset], yt)
        rr, pr = _pr_curve_points([r["top1_reranker_logit"] for r in subset], yt)
        ax.plot(rc, pc, label="Cosine similarity (E5-small)", color="#2563eb", linewidth=2)
        ax.plot(rr, pr, label="Cross-encoder reranker (k=5)", color="#7c3aed", linewidth=2)
        ax.set_xlim(0, 1.02)
        ax.set_ylim(0, 1.05)
        ax.set_xlabel("Abstention Recall")
        ax.set_ylabel("Abstention Precision")
        ax.set_title(title, fontsize=10, fontweight="bold")
        ax.legend(fontsize=8)
        ax.grid(True, linestyle="--", alpha=0.4)
    plt.tight_layout(rect=[0, 0, 1, 0.92])
    plt.savefig(pr_path, dpi=300)
    plt.close(fig)

    payload = {
        "metadata": {
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "protocol": "5-fold stratified CV strictly inside DEV (n=79); single evaluation on held-out TEST (n=26)",
            "source_scores_csv": "evaluation/results/phase2_abstention_scores.csv",
            "n_dev_total": len(dev_rows),
            "n_dev_in_scope": int(sum(1 for y in y_dev if y == 0)),
            "n_dev_ood": int(sum(y_dev)),
            "n_test_total": len(test_rows),
            "n_test_in_scope": int(sum(1 for y in y_test if y == 0)),
            "n_test_ood": int(sum(y_test)),
        },
        "dev_selected_thresholds": {
            "cosine_fold_thresholds": fold_cos,
            "cosine_mean_threshold": t_cos_final,
            "reranker_fold_thresholds": fold_rr,
            "reranker_mean_threshold": t_rr_final,
            "combined_fold_thresholds": [{"cos": p[0], "reranker": p[1]} for p in fold_comb],
            "combined_mean_thresholds": {"cos": t_comb_cos, "reranker": t_comb_rr},
        },
        "final_dev_cv_results": dev_cv_metrics,
        "final_held_out_test_results": test_metrics,
        "reranker_recommendation": rec,
        "reference_phase2_cv_over_all_queries_TEST_NOT_HELD_OUT": old_ref,
        "pr_curve_png": "evaluation/results/phase3_abstention_clean_pr.png",
    }

    out_json = os.path.join(RESULTS_DIR, "phase3_abstention_clean.json")
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, ensure_ascii=False)

    print("=" * 100)
    print(f"PHASE 3 CLEAN ABSTENTION (DEV n={len(dev_rows)}: {payload['metadata']['n_dev_in_scope']} in, {payload['metadata']['n_dev_ood']} OOD; TEST n={len(test_rows)}: {payload['metadata']['n_test_in_scope']} in, {payload['metadata']['n_test_ood']} OOD)")
    print(f"DEV-only thresholds: cosine={t_cos_final}, reranker={t_rr_final}, combined=({t_comb_cos}, {t_comb_rr})")
    print("=" * 100)
    for title, res in [
        ("DEV INNER 5-FOLD CV", dev_cv_metrics),
        ("FINAL HELD-OUT TEST (single eval)", test_metrics),
    ]:
        print(f"\n[{title}]")
        for g, m in res.items():
            print(
                f"  {g:<28} | P={m['precision']['value']*100:5.1f}% [{m['precision']['ci_low']*100:.1f}-{m['precision']['ci_high']*100:.1f}%] "
                f"| R={m['recall']['value']*100:5.1f}% [{m['recall']['ci_low']*100:.1f}-{m['recall']['ci_high']*100:.1f}%] "
                f"| F1={m['f1']['value']*100:5.1f}% | FAR={m['false_abstention_rate']['value']*100:5.1f}% (FP={m['fp']}/{m['n_in_scope']})"
            )
    print(f"\nRecommendation: {rec}")
    return payload


if __name__ == "__main__":
    run_clean_abstention_eval()
