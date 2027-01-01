import os
import sys

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
BACKEND_DIR = os.path.join(ROOT_DIR, "backend")
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from app.db.session import SessionLocal
from app.models.clause_supersession import ClauseSupersession
from app.services.reasoning.clause_supersession import (
    SupersessionMapping,
    apply_clause_promotion,
    load_supersession_rules,
)
from app.services.vector_store.chroma_service import ChromaVectorService, VectorSearchResult


def _vr(chunk_id: str, doc_no: str, page: int, score: float, content: str = "") -> VectorSearchResult:
    return VectorSearchResult(
        chunk_id=chunk_id,
        document_id="d",
        doc_number=doc_no,
        scheme_code="TN_PUDHUMAI_PENN",
        scheme_title="Pudhumai Penn",
        page_number=page,
        content=content,
        score=score,
        effective_date="2023-05-18",
        status="active",
        source_url="https://example.gov.in",
    )


def test_clause_supersessions_db_rows_present():
    db = SessionLocal()
    try:
        rows = db.query(ClauseSupersession).all()
        assert len(rows) == 3
        assert all(r.relation_type == "amended_in_part" for r in rows)
        refs = {r.old_clause_ref for r in rows}
        assert refs == {"Clause 3.2", "Clause 3.4"}
    finally:
        db.close()


def test_promotion_rule_order_and_note_attachment():
    rule = SupersessionMapping(
        old_chunk_id="old-c",
        new_chunk_id="new-c",
        old_doc_number="G.O. (Ms) No. 12",
        old_clause_ref="Clause 3.4",
        new_doc_number="G.O. (Ms) No. 34",
        new_clause_ref="Clause 3.2(A)",
        relation_type="amended_in_part",
        citation_note="Clause 3.4 of G.O. 12 was amended by G.O. 34.",
    )
    # Both present, new below old -> promote new immediately before old; others keep order
    res = apply_clause_promotion(
        [_vr("other-1", "X", 1, 0.9), _vr("old-c", "G.O. (Ms) No. 12", 2, 0.85), _vr("other-2", "Y", 1, 0.83), _vr("new-c", "G.O. (Ms) No. 34", 1, 0.82)],
        [rule],
        top_k=4,
    )
    assert [r.chunk_id for r in res] == ["other-1", "new-c", "old-c", "other-2"]
    assert res[2].amendment_note == "Clause 3.4 of G.O. 12 was amended by G.O. 34."

    # Superseding chunk already ahead of flagged chunk -> keep exact order
    res_already = apply_clause_promotion(
        [_vr("new-c", "G.O. (Ms) No. 34", 1, 0.90), _vr("other-1", "X", 1, 0.85), _vr("old-c", "G.O. (Ms) No. 12", 2, 0.80)],
        [rule],
        top_k=3,
    )
    assert [r.chunk_id for r in res_already] == ["new-c", "other-1", "old-c"]
    assert res_already[2].amendment_note == "Clause 3.4 of G.O. 12 was amended by G.O. 34."

    # Superseding chunk absent -> preserve order AND still attach amendment_note
    res_absent = apply_clause_promotion(
        [_vr("old-c", "G.O. (Ms) No. 12", 2, 0.85), _vr("other-1", "X", 1, 0.80)],
        [rule],
        top_k=2,
    )
    assert [r.chunk_id for r in res_absent] == ["old-c", "other-1"]
    assert res_absent[0].amendment_note == "Clause 3.4 of G.O. 12 was amended by G.O. 34."


def test_promotion_keeps_top5_flagged_chunk_in_top5_and_orders_sup_before_it():
    rules = [
        SupersessionMapping(
            old_chunk_id="old-c",
            new_chunk_id="sup-early",
            old_doc_number="G.O. (Ms) No. 12",
            old_clause_ref="Clause 3.4",
            new_doc_number="G.O. (Ms) No. 34",
            new_clause_ref="Clause 3.2(A)",
            relation_type="amended_in_part",
            citation_note="Clause 3.4 of G.O. 12 was amended by G.O. 34.",
        ),
        SupersessionMapping(
            old_chunk_id="old-c",
            new_chunk_id="sup-late",
            old_doc_number="G.O. (Ms) No. 12",
            old_clause_ref="Clause 3.4",
            new_doc_number="G.O. (Ms) No. 34",
            new_clause_ref="Clause 3.2(B)",
            relation_type="amended_in_part",
            citation_note="Clause 3.4 of G.O. 12 was amended by G.O. 34.",
        ),
    ]
    # Flagged chunk at rank 3 (top-5), earliest superseding chunk at rank 7 (outside top-5)
    # Promotion brings sup-early to rank 3 (just before old-c), leaving old-c at rank 4 (still top-5!).
    items = [
        _vr("a1", "X", 1, 0.95),
        _vr("a2", "X", 1, 0.92),
        _vr("old-c", "G.O. (Ms) No. 12", 2, 0.90),
        _vr("a3", "X", 1, 0.88),
        _vr("a4", "X", 1, 0.85),
        _vr("a5", "X", 1, 0.82),
        _vr("sup-early", "G.O. (Ms) No. 34", 1, 0.80),
        _vr("sup-late", "G.O. (Ms) No. 34", 1, 0.78),
    ]
    out = apply_clause_promotion(items, rules, top_k=5)
    ids = [r.chunk_id for r in out]
    assert ids == ["a1", "a2", "sup-early", "old-c", "a3"]
    assert "old-c" in ids  # stayed in top-5
    assert ids.index("sup-early") < ids.index("old-c")  # superseding chunk appears before flagged chunk


def test_private_unaided_school_still_retrieves_go12_clause_34_in_top5():
    rules = load_supersession_rules()
    assert len(rules) == 3
    vs = ChromaVectorService()
    results = vs.search(
        "Are students from private unaided schools eligible for Pudhumai Penn scheme?",
        top_k=5,
        prefer_active=True,
    )
    matches = [
        (i, r) for i, r in enumerate(results)
        if r.doc_number == "G.O. (Ms) No. 12" and r.page_number == 2 and "private unaided" in r.content.lower()
    ]
    assert matches, f"G.O. 12 Clause 3.4 missing from top-5: {[(r.doc_number, r.page_number) for r in results]}"
    idx_old, old_item = matches[0]
    assert old_item.amendment_note and "Clause 3.4 of G.O. 12 was amended by G.O. 34" in old_item.amendment_note
    # Verify a superseding G.O. 34 chunk appears before it in top-5
    assert any(r.doc_number == "G.O. (Ms) No. 34" for r in results[:idx_old])
