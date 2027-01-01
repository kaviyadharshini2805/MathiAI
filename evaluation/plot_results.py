import json
import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
METRICS_JSON = os.path.join(ROOT_DIR, "evaluation", "results", "phase1_metrics.json")
OUTPUT_PNG = os.path.join(ROOT_DIR, "docs", "evaluation_results.png")


def _err_pct(ci_obj):
    mean = ci_obj["mean"] * 100.0
    low = max(0.0, mean - ci_obj["ci_low"] * 100.0)
    high = max(0.0, ci_obj["ci_high"] * 100.0 - mean)
    return mean, [low, high]


def generate_benchmark_charts(metrics_path: str = METRICS_JSON, output_path: str = OUTPUT_PNG):
    with open(metrics_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    meta = data["metadata"]
    ret = data["retrieval"]
    cfg_order = [
        ("dense_only", "Dense Only\n(Baseline)"),
        ("version_filter_only", "+ Version\nFilter"),
        ("glossary_only", "+ Cross-Lingual\nGlossary"),
        ("full_pipeline", "Full Pipeline\n(Both)"),
    ]

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    fig, ((ax1, ax2), (ax3, ax4)) = plt.subplots(2, 2, figsize=(14, 9.8))
    fig.suptitle(
        f"Phase 1 Measured Evaluation & Ablation Results (n = {meta['n_queries']} queries: "
        f"{meta['n_dev']} dev, {meta['n_test']} test)\n"
        f"Source: evaluation/results/phase1_metrics.json  |  Model: {meta['embedding_model']} (offline)",
        fontsize=12.5,
        fontweight="bold",
        y=0.98,
    )

    # Subplot 1: Retrieval Ablation (ALL in-domain) with 95% bootstrap CI error bars
    x = np.arange(len(cfg_order))
    w = 0.25
    p1_means, p1_errs = [], []
    p3_means, p3_errs = [], []
    pg1_means, pg1_errs = [], []
    for k, _ in cfg_order:
        s = ret[k]["all"]
        m, e = _err_pct(s["precision_at_1"])
        p1_means.append(m); p1_errs.append(e)
        m, e = _err_pct(s["precision_at_3"])
        p3_means.append(m); p3_errs.append(e)
        m, e = _err_pct(s["page_citation_at_1"])
        pg1_means.append(m); pg1_errs.append(e)

    b1 = ax1.bar(x - w, p1_means, w, yerr=np.array(p1_errs).T, capsize=3, label="Doc P@1 (%)", color="#2563eb")
    b2 = ax1.bar(x, p3_means, w, yerr=np.array(p3_errs).T, capsize=3, label="Doc P@3 (%)", color="#0ea5e9")
    b3 = ax1.bar(x + w, pg1_means, w, yerr=np.array(pg1_errs).T, capsize=3, label="Strict Page@1 (%)", color="#1e3a8a")
    ax1.set_xticks(x)
    ax1.set_xticklabels([lbl for _, lbl in cfg_order], fontsize=8.5)
    ax1.set_ylim(0, 118)
    ax1.set_ylabel("Score (%) with 95% CI", fontsize=9.5, fontweight="bold")
    ax1.set_title(f"1. Retrieval Ablation — All In-Domain (n={ret['full_pipeline']['all']['n_in_domain']})", fontsize=10.5, fontweight="bold")
    ax1.legend(loc="lower right", fontsize=8)
    ax1.grid(axis="y", linestyle="--", alpha=0.4)
    for bars, errs in ((b1, p1_errs), (b2, p3_errs), (b3, pg1_errs)):
        for bar, err in zip(bars, errs):
            h = bar.get_height()
            top = h + err[1] + 1.5
            ax1.text(bar.get_x() + bar.get_width() / 2.0, top, f"{h:.0f}", ha="center", va="bottom", fontsize=7.0, fontweight="bold")

    # Subplot 2: Full Pipeline by Language (DEV/TEST combined; Hindi marked separate)
    lang_keys = [
        ("en", "English\n(en)"),
        ("ta_pure", "Tamil Pure\n(ta)"),
        ("ta_codemix", "Tamil-EN\nCode-Mix"),
        ("hi", "Hindi*\n(small n)"),
    ]
    xl = np.arange(len(lang_keys))
    wl = 0.34
    fp_lang = ret["full_pipeline"]["by_language"]
    lp1 = [fp_lang[k]["precision_at_1"]["mean"] * 100.0 for k, _ in lang_keys]
    lp3 = [fp_lang[k]["precision_at_3"]["mean"] * 100.0 for k, _ in lang_keys]
    lns = [fp_lang[k]["n_in_domain"] for k, _ in lang_keys]
    ax2.bar(xl - wl / 2, lp1, wl, label="P@1 (%)", color="#059669")
    ax2.bar(xl + wl / 2, lp3, wl, label="P@3 (%)", color="#34d399")
    ax2.set_xticks(xl)
    ax2.set_xticklabels([f"{lbl}\n(n={n})" for (_, lbl), n in zip(lang_keys, lns)], fontsize=8.5)
    ax2.set_ylim(0, 118)
    ax2.set_ylabel("Retrieval Score (%)", fontsize=9.5, fontweight="bold")
    ax2.set_title("2. Full Pipeline by Language (*Hindi reported separately)", fontsize=10.5, fontweight="bold")
    ax2.legend(loc="lower right", fontsize=8)
    ax2.grid(axis="y", linestyle="--", alpha=0.4)
    for i, (v1, v3) in enumerate(zip(lp1, lp3)):
        ax2.text(i - wl / 2, v1 + 2, f"{v1:.1f}", ha="center", va="bottom", fontsize=7.5, fontweight="bold")
        ax2.text(i + wl / 2, v3 + 2, f"{v3:.1f}", ha="center", va="bottom", fontsize=7.5, fontweight="bold")

    # Subplot 3: Superseded-Version Leakage Rate Across Configs (n=10 traps)
    sup1 = [ret[k]["all"]["version_traps"]["superseded_at_1_rate"] * 100.0 for k, _ in cfg_order]
    n_traps = ret["full_pipeline"]["all"]["version_traps"]["n"]
    sbars = ax3.bar(x, sup1, width=0.5, color=["#dc2626", "#059669", "#b91c1c", "#059669"])
    ax3.set_xticks(x)
    ax3.set_xticklabels([lbl for _, lbl in cfg_order], fontsize=8.5)
    ax3.set_ylim(0, 70)
    ax3.set_ylabel("Superseded Doc @ Rank 1 (%)", fontsize=9.5, fontweight="bold")
    ax3.set_title(f"3. Superseded-Policy Leakage on Version Traps (n={n_traps}; lower is better)", fontsize=10.5, fontweight="bold")
    ax3.grid(axis="y", linestyle="--", alpha=0.4)
    for bar in sbars:
        h = bar.get_height()
        ax3.text(bar.get_x() + bar.get_width() / 2.0, h + 1.5, f"{h:.1f}%", ha="center", va="bottom", fontsize=9, fontweight="bold")

    # Subplot 4: OOD Abstention & Module Checks (Measured)
    oa = ret["full_pipeline"]["all"]["ood_abstention"]
    el = data["eligibility"]
    cv = data["claim_verification_smoke"]
    ct = data["contradictions"]
    m_labels = [
        f"OOD Abstain\nCosine only\n(n={oa['n']})",
        f"OOD Abstain\nw/ KW gate\n(n={oa['n']})",
        f"Eligibility\nEngine\n({el['correct']}/{el['total']})",
        f"Claim Check\nExact\n({cv['exact_correct']}/{cv['total']})",
        f"Contradiction\nDB Lookup\n({ct['correct']}/{ct['total']})",
    ]
    m_vals = [
        oa["cosine_only_rate"] * 100.0,
        oa["with_keyword_gate_rate"] * 100.0,
        el["accuracy"] * 100.0,
        cv["exact_accuracy"] * 100.0,
        ct["accuracy"] * 100.0,
    ]
    mbars = ax4.bar(np.arange(len(m_labels)), m_vals, width=0.58, color=["#d97706", "#f59e0b", "#059669", "#7c3aed", "#0284c7"])
    ax4.set_xticks(np.arange(len(m_labels)))
    ax4.set_xticklabels(m_labels, fontsize=7.8)
    ax4.set_ylim(0, 118)
    ax4.set_ylabel("Rate / Accuracy (%)", fontsize=9.5, fontweight="bold")
    ax4.set_title("4. Abstention, Eligibility, Claim Check & Contradictions", fontsize=10.5, fontweight="bold")
    ax4.grid(axis="y", linestyle="--", alpha=0.4)
    for bar in mbars:
        h = bar.get_height()
        ax4.text(bar.get_x() + bar.get_width() / 2.0, h + 2, f"{h:.1f}%", ha="center", va="bottom", fontsize=8.2, fontweight="bold")

    plt.tight_layout(rect=[0, 0.02, 1, 0.92])
    plt.savefig(output_path, dpi=300)
    print(f"Benchmark chart generated from {metrics_path} -> {output_path}")


if __name__ == "__main__":
    generate_benchmark_charts()
