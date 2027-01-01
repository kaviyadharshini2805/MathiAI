"""
Phase 4 Part B — Idempotently create and seed the clause_supersessions mapping table.

Approved mappings (relation_type = 'amended_in_part'):
1. G.O. (Ms) No. 12 p2 chunk 4 (Clause 3.2) -> G.O. (Ms) No. 34 p1 chunk 2 (Clause 3.2(A))
2. G.O. (Ms) No. 12 p2 chunk 5 (Clause 3.4) -> G.O. (Ms) No. 34 p1 chunk 2 (Clause 3.2(A))
   and p1 chunk 3 (Clause 3.2(B)).
   (Private unaided schools and English-medium aided schools remain ineligible.)

Does NOT touch ./chroma_data or ./chroma_data_e5_small.
"""
import os
import sys

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
BACKEND_DIR = os.path.join(ROOT_DIR, "backend")
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

os.environ.setdefault("SECRET_KEY", "seed-script-unused-key")

from app.db.session import Base, SessionLocal, engine
from app.models.clause_supersession import ClauseSupersession
from app.models.document import DocumentChunk, GovernmentDocument

MAPPINGS = [
    {
        "scheme_code": "TN_PUDHUMAI_PENN",
        "old_doc_number": "G.O. (Ms) No. 12",
        "old_page": 2,
        "old_chunk_index": 4,
        "old_clause_ref": "Clause 3.2",
        "new_doc_number": "G.O. (Ms) No. 34",
        "new_page": 1,
        "new_chunk_index": 2,
        "new_clause_ref": "Clause 3.2(A)",
        "relation_type": "amended_in_part",
        "citation_note": "Clause 3.2 of G.O. 12 was amended by G.O. 34 (Clause 3.2(A) extends eligibility to Tamil-medium Government-Aided schools).",
    },
    {
        "scheme_code": "TN_PUDHUMAI_PENN",
        "old_doc_number": "G.O. (Ms) No. 12",
        "old_page": 2,
        "old_chunk_index": 5,
        "old_clause_ref": "Clause 3.4",
        "new_doc_number": "G.O. (Ms) No. 34",
        "new_page": 1,
        "new_chunk_index": 2,
        "new_clause_ref": "Clause 3.2(A)",
        "relation_type": "amended_in_part",
        "citation_note": "Clause 3.4 of G.O. 12 was amended by G.O. 34 (private unaided and English-medium aided schools remain ineligible).",
    },
    {
        "scheme_code": "TN_PUDHUMAI_PENN",
        "old_doc_number": "G.O. (Ms) No. 12",
        "old_page": 2,
        "old_chunk_index": 5,
        "old_clause_ref": "Clause 3.4",
        "new_doc_number": "G.O. (Ms) No. 34",
        "new_page": 1,
        "new_chunk_index": 3,
        "new_clause_ref": "Clause 3.2(B)",
        "relation_type": "amended_in_part",
        "citation_note": "Clause 3.4 of G.O. 12 was amended by G.O. 34 (private unaided and English-medium aided schools remain ineligible).",
    },
]


def _find_chunk(db, doc_number: str, page_number: int, chunk_index: int) -> DocumentChunk:
    doc = db.query(GovernmentDocument).filter(GovernmentDocument.document_number == doc_number).first()
    if not doc:
        raise RuntimeError(f"Document not found: {doc_number}")
    chunk = (
        db.query(DocumentChunk)
        .filter(
            DocumentChunk.document_id == doc.id,
            DocumentChunk.page_number == page_number,
            DocumentChunk.chunk_index == chunk_index,
        )
        .first()
    )
    if not chunk:
        raise RuntimeError(f"Chunk not found: {doc_number} p{page_number} idx{chunk_index}")
    return chunk


def seed() -> None:
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        inserted = 0
        for m in MAPPINGS:
            old_ch = _find_chunk(db, m["old_doc_number"], m["old_page"], m["old_chunk_index"])
            new_ch = _find_chunk(db, m["new_doc_number"], m["new_page"], m["new_chunk_index"])
            exists = (
                db.query(ClauseSupersession)
                .filter(
                    ClauseSupersession.old_chunk_id == old_ch.id,
                    ClauseSupersession.new_chunk_id == new_ch.id,
                )
                .first()
            )
            if not exists:
                db.add(
                    ClauseSupersession(
                        scheme_code=m["scheme_code"],
                        old_doc_number=m["old_doc_number"],
                        old_page_number=m["old_page"],
                        old_chunk_id=old_ch.id,
                        old_clause_ref=m["old_clause_ref"],
                        new_doc_number=m["new_doc_number"],
                        new_page_number=m["new_page"],
                        new_chunk_id=new_ch.id,
                        new_clause_ref=m["new_clause_ref"],
                        relation_type=m["relation_type"],
                        citation_note=m["citation_note"],
                    )
                )
                inserted += 1
        db.commit()
        total = db.query(ClauseSupersession).count()
        print(f"clause_supersessions seeded: inserted={inserted}, total={total}")
    finally:
        db.close()


if __name__ == "__main__":
    seed()
