"""
Clause-level supersession post-filter (fixed deterministic PROMOTION rule, no tuned constants).

Rule:
- Retrieve top-20 candidate chunks (works identically for MiniLM and E5 collections
  without modifying any existing ChromaDB collection).
- If a flagged older chunk (old_chunk_id) AND at least one of its superseding chunks
  (new_chunk_id) are both present in the top-20 candidates, and the earliest superseding
  chunk is ranked BELOW the flagged chunk, promote that earliest superseding chunk to
  immediately BEFORE the flagged chunk; leave all other chunks in order.
- Attach citation_note as amendment_note on any flagged chunk returned.
"""
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Set


@dataclass(frozen=True)
class SupersessionMapping:
    old_chunk_id: str
    new_chunk_id: str
    old_doc_number: str
    old_clause_ref: str
    new_doc_number: str
    new_clause_ref: str
    relation_type: str
    citation_note: str


def load_supersession_rules(db=None) -> List[SupersessionMapping]:
    """Load clause_supersessions mappings from SQLite/SQLAlchemy DB."""
    owns_db = False
    try:
        if db is None:
            from app.db.session import SessionLocal
            db = SessionLocal()
            owns_db = True
        from app.models.clause_supersession import ClauseSupersession

        rows = db.query(ClauseSupersession).all()
        return [
            SupersessionMapping(
                old_chunk_id=r.old_chunk_id,
                new_chunk_id=r.new_chunk_id,
                old_doc_number=r.old_doc_number,
                old_clause_ref=r.old_clause_ref,
                new_doc_number=r.new_doc_number,
                new_clause_ref=r.new_clause_ref,
                relation_type=r.relation_type,
                citation_note=r.citation_note,
            )
            for r in rows
        ]
    except Exception:
        # Gracefully no-op if the table has not been seeded yet
        return []
    finally:
        if owns_db and db is not None:
            db.close()


def apply_clause_downranking(
    results: List,
    rules: Sequence[SupersessionMapping],
    top_k: int,
) -> List:
    """
    Re-rank candidate results using the fixed clause-level down-ranking rule and
    return the top_k items. Does NOT mutate existing ChromaDB collections.
    """
    if not results or not rules:
        return results[:top_k]

    by_old: Dict[str, List[SupersessionMapping]] = {}
    for rule in rules:
        by_old.setdefault(rule.old_chunk_id, []).append(rule)

    # Always attach amendment_note metadata to any flagged chunk in the candidate pool
    for item in results:
        matched = by_old.get(item.chunk_id)
        if matched:
            # Deduplicate notes preserving order
            notes = list(dict.fromkeys(r.citation_note for r in matched if r.citation_note))
            item.amendment_note = " ".join(notes)

    ordered = list(results)
    # Process flagged chunks; promote earliest superseding chunk immediately before flagged chunk
    for old_id, old_rules in by_old.items():
        superseding_ids: Set[str] = {r.new_chunk_id for r in old_rules}
        old_idx = next((i for i, r in enumerate(ordered) if r.chunk_id == old_id), None)
        if old_idx is None:
            continue
        sup_indices = [i for i, r in enumerate(ordered) if r.chunk_id in superseding_ids]
        if not sup_indices:
            # Superseding chunk not present in top-20: keep original order
            continue
        first_sup_idx = min(sup_indices)
        if first_sup_idx > old_idx:
            sup_item = ordered.pop(first_sup_idx)
            ordered.insert(old_idx, sup_item)

    return ordered[:top_k]


# Explicit alias for the promotion rule
apply_clause_promotion = apply_clause_downranking
