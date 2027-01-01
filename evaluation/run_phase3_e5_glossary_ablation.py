"""
Pre-registered E5-small glossary ablation decision:
- Choose by higher DEV MRR, tie-break by DEV Strict Page@1.
- If the 95% bootstrap CIs of DEV MRR overlap, choose NO glossary.
- Confirm once on held-out TEST.
"""
import json
import os
from datetime import datetime, timezone

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
RESULTS_DIR = os.path.join(ROOT_DIR, "evaluation", "results")
P2_RET_JSON = os.path.join(RESULTS_DIR, "phase2_retrieval_metrics.json")


def run_decision():
    with open(P2_RET_JSON, "r", encoding="utf-8") as f:
        data = json.load(f)

    no_g = data["configs"]["e5_small_no_glossary"]
    with_g = data["configs"]["e5_small_with_glossary"]

    dev_no = no_g["dev"]
    dev_with = with_g["dev"]
    test_no = no_g["test"]
    test_with = with_g["test"]

    ci_no = dev_no["mrr"]
    ci_with = dev_with["mrr"]
    cis_overlap = not (ci_no["ci_high"] < ci_with["ci_low"] or ci_with["ci_high"] < ci_no["ci_low"])

    if cis_overlap:
        chosen = "e5_small_no_glossary"
        use_glossary = False
        reason = (
            f"DEV MRR 95% CIs overlap (no_glossary: {ci_no['mean']:.3f} [{ci_no['ci_low']:.3f}-{ci_no['ci_high']:.3f}] "
            f"vs with_glossary: {ci_with['mean']:.3f} [{ci_with['ci_low']:.3f}-{ci_with['ci_high']:.3f}]); "
            "per pre-registered rule, choose NO glossary."
        )
    elif dev_with["mrr"]["mean"] > dev_no["mrr"]["mean"]:
        chosen = "e5_small_with_glossary"
        use_glossary = True
        reason = "with_glossary has strictly higher non-overlapping DEV MRR."
    elif dev_no["mrr"]["mean"] > dev_with["mrr"]["mean"]:
        chosen = "e5_small_no_glossary"
        use_glossary = False
        reason = "no_glossary has strictly higher non-overlapping DEV MRR."
    else:
        chosen = "e5_small_with_glossary" if dev_with["page_citation_at_1"]["mean"] > dev_no["page_citation_at_1"]["mean"] else "e5_small_no_glossary"
        use_glossary = chosen == "e5_small_with_glossary"
        reason = "DEV MRR tied without overlap; broke tie by DEV Strict Page@1."

    test_chosen = test_with if use_glossary else test_no
    payload = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "rule": "higher DEV MRR, tie-break DEV Strict Page@1; if DEV MRR 95% CIs overlap -> NO glossary",
        "dev_mrr_cis_overlap": cis_overlap,
        "decision": chosen,
        "recommended_use_cross_lingual_glossary": use_glossary,
        "reason": reason,
        "dev_comparison": {
            "e5_small_no_glossary": {"mrr": ci_no, "page_at_1": dev_no["page_citation_at_1"], "p1": dev_no["precision_at_1"], "p3": dev_no["precision_at_3"]},
            "e5_small_with_glossary": {"mrr": ci_with, "page_at_1": dev_with["page_citation_at_1"], "p1": dev_with["precision_at_1"], "p3": dev_with["precision_at_3"]},
        },
        "test_confirmation_chosen": {
            "config": chosen,
            "mrr": test_chosen["mrr"],
            "page_at_1": test_chosen["page_citation_at_1"],
            "p1": test_chosen["precision_at_1"],
            "p3": test_chosen["precision_at_3"],
        },
        "test_reference_other": {
            "config": "e5_small_with_glossary" if not use_glossary else "e5_small_no_glossary",
            "mrr": (test_no if use_glossary else test_with)["mrr"],
            "page_at_1": (test_no if use_glossary else test_with)["page_citation_at_1"],
        },
    }

    out_path = os.path.join(RESULTS_DIR, "phase3_e5_glossary_decision.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, ensure_ascii=False)

    print(f"DEV MRR CIs overlap: {cis_overlap}")
    print(f"DECISION: {chosen} (USE_CROSS_LINGUAL_GLOSSARY={use_glossary})")
    print(f"Reason: {reason}")
    print(f"TEST confirmation ({chosen}): MRR={test_chosen['mrr']['mean']:.3f}, P@1={test_chosen['precision_at_1']['mean']*100:.1f}%, P@3={test_chosen['precision_at_3']['mean']*100:.1f}%, Page@1={test_chosen['page_citation_at_1']['mean']*100:.1f}%")
    return payload


if __name__ == "__main__":
    run_decision()
