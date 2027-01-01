from typing import List, Dict, Any, Optional
from datetime import date
from sqlalchemy.orm import Session
from app.models.contradiction import Contradiction
from app.models.document import GovernmentDocument
from app.models.scheme import Scheme

class ContradictionResolutionResult:
    def __init__(
        self,
        topic: str,
        primary_doc_number: str,
        primary_effective_date: str,
        conflicting_doc_number: str,
        conflicting_effective_date: str,
        primary_passage: str,
        conflicting_passage: str,
        status: str,
        resolution_explanation: str
    ):
        self.topic = topic
        self.primary_doc_number = primary_doc_number
        self.primary_effective_date = primary_effective_date
        self.conflicting_doc_number = conflicting_doc_number
        self.conflicting_effective_date = conflicting_effective_date
        self.primary_passage = primary_passage
        self.conflicting_passage = conflicting_passage
        self.status = status
        self.resolution_explanation = resolution_explanation

    def to_dict(self) -> Dict[str, Any]:
        return {
            "topic": self.topic,
            "primary_doc_number": self.primary_doc_number,
            "primary_effective_date": self.primary_effective_date,
            "conflicting_doc_number": self.conflicting_doc_number,
            "conflicting_effective_date": self.conflicting_effective_date,
            "primary_passage": self.primary_passage,
            "conflicting_passage": self.conflicting_passage,
            "status": self.status,
            "resolution_explanation": self.resolution_explanation
        }

class ContradictionService:
    @staticmethod
    def get_scheme_contradictions(db: Session, scheme_code: str) -> List[ContradictionResolutionResult]:
        scheme = db.query(Scheme).filter(Scheme.code == scheme_code).first()
        if not scheme:
            return []

        contradictions = db.query(Contradiction).filter(Contradiction.scheme_id == scheme.id).all()
        results = []

        for c in contradictions:
            p_doc = c.primary_doc
            c_doc = c.conflicting_doc
            results.append(ContradictionResolutionResult(
                topic=c.topic,
                primary_doc_number=p_doc.document_number if p_doc else "Current Active G.O.",
                primary_effective_date=str(p_doc.effective_date) if p_doc else "Unknown",
                conflicting_doc_number=c_doc.document_number if c_doc else "Older Circular",
                conflicting_effective_date=str(c_doc.effective_date) if c_doc else "Unknown",
                primary_passage=c.primary_passage,
                conflicting_passage=c.conflicting_passage,
                status=c.resolution_status,
                resolution_explanation=c.resolution_explanation or "Resolved by subsequent executive amendment order."
            ))

        return results

    @staticmethod
    def resolve_effective_authority(doc1: GovernmentDocument, doc2: GovernmentDocument) -> Dict[str, Any]:
        """
        Determines legal precedence based on explicit superseding references and effective dates.
        """
        if doc1.superseded_by_id == doc2.id:
            return {
                "active_document": doc2.document_number,
                "superseded_document": doc1.document_number,
                "reason": f"Explicitly superseded by order {doc2.document_number} effective {doc2.effective_date}."
            }
        elif doc2.superseded_by_id == doc1.id:
            return {
                "active_document": doc1.document_number,
                "superseded_document": doc2.document_number,
                "reason": f"Explicitly superseded by order {doc1.document_number} effective {doc1.effective_date}."
            }
        
        # Compare effective dates
        if doc1.effective_date > doc2.effective_date:
            return {
                "active_document": doc1.document_number,
                "superseded_document": doc2.document_number,
                "reason": f"Order {doc1.document_number} has later effective date ({doc1.effective_date}) than {doc2.document_number} ({doc2.effective_date})."
            }
        elif doc2.effective_date > doc1.effective_date:
            return {
                "active_document": doc2.document_number,
                "superseded_document": doc1.document_number,
                "reason": f"Order {doc2.document_number} has later effective date ({doc2.effective_date}) than {doc1.document_number} ({doc1.effective_date})."
            }
        else:
            return {
                "active_document": None,
                "conflict_status": "unresolved",
                "reason": "Both documents have identical effective dates; administrative gazette clarification required."
            }
