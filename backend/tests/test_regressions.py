import json
import os

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
TOLERANCE = 0.01  # Small tolerance for tie/floating-point determinism

# Recorded baseline floors (read directly from Phase 1/3 baseline artifacts)
EXPECTED_MIN_PHASE1_DEV_P3 = 0.898
EXPECTED_MIN_PHASE1_TEST_P3 = 0.875
EXPECTED_MIN_E5_DEV_P3 = 1.0
EXPECTED_MIN_E5_TEST_P3 = 1.0
EXPECTED_MIN_ABSTENTION_DEV_RECALL = 0.90
EXPECTED_MIN_ABSTENTION_TEST_RECALL = 0.70


def test_e5_retrieval_p3_does_not_regress_below_baseline():
    path = os.path.join(ROOT_DIR, "evaluation", "results", "phase3_e5_glossary_decision.json")
    data = json.load(open(path, "r", encoding="utf-8"))
    dev_p3 = data["dev_comparison"]["e5_small_no_glossary"]["p3"]["mean"]
    test_p3 = data["test_confirmation_chosen"]["p3"]["mean"]
    assert dev_p3 >= EXPECTED_MIN_E5_DEV_P3 - TOLERANCE, f"E5 DEV P@3 regressed: {dev_p3}"
    assert test_p3 >= EXPECTED_MIN_E5_TEST_P3 - TOLERANCE, f"E5 TEST P@3 regressed: {test_p3}"


def test_abstention_recall_does_not_regress_below_baseline():
    path = os.path.join(ROOT_DIR, "evaluation", "results", "phase3_abstention_clean.json")
    data = json.load(open(path, "r", encoding="utf-8"))
    dev_recall = data["final_dev_cv_results"]["cosine_only"]["recall"]["value"]
    test_recall = data["final_held_out_test_results"]["cosine_only"]["recall"]["value"]
    assert dev_recall >= EXPECTED_MIN_ABSTENTION_DEV_RECALL - TOLERANCE, f"DEV abstention recall regressed: {dev_recall}"
    assert test_recall >= EXPECTED_MIN_ABSTENTION_TEST_RECALL - TOLERANCE, f"TEST abstention recall regressed: {test_recall}"


def test_phase1_minilm_p3_baseline_preserved():
    path = os.path.join(ROOT_DIR, "evaluation", "results", "phase1_metrics.json")
    data = json.load(open(path, "r", encoding="utf-8"))
    dev_p3 = data["retrieval"]["full_pipeline"]["dev"]["precision_at_3"]["mean"]
    test_p3 = data["retrieval"]["full_pipeline"]["test"]["precision_at_3"]["mean"]
    assert dev_p3 >= EXPECTED_MIN_PHASE1_DEV_P3 - TOLERANCE, f"Phase 1 DEV P@3 regressed: {dev_p3}"
    assert test_p3 >= EXPECTED_MIN_PHASE1_TEST_P3 - TOLERANCE, f"Phase 1 TEST P@3 regressed: {test_p3}"
