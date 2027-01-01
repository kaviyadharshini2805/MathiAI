import os
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session
from app.api.deps import get_db
from app.models.document import GovernmentDocument
from app.models.scheme import Scheme
from app.schemas.scheme import DocumentBrief

router = APIRouter(prefix="/documents", tags=["Government Documents & Version Tracking"])

@router.get("", response_model=List[DocumentBrief])
def list_documents(
    scheme_code: Optional[str] = None,
    status_filter: Optional[str] = None,
    db: Session = Depends(get_db)
):
    query = db.query(GovernmentDocument)
    if scheme_code:
        scheme = db.query(Scheme).filter(Scheme.code == scheme_code).first()
        if scheme:
            query = query.filter(GovernmentDocument.scheme_id == scheme.id)
    if status_filter:
        query = query.filter(GovernmentDocument.status == status_filter)

    docs = query.order_by(GovernmentDocument.effective_date.desc()).all()
    return [
        DocumentBrief(
            id=d.id,
            title=d.title,
            document_number=d.document_number,
            version=d.version,
            publication_date=str(d.publication_date),
            effective_date=str(d.effective_date),
            status=d.status,
            source_url=d.source_url,
            authority_issuer=d.authority_issuer,
            total_pages=d.total_pages
        ) for d in docs
    ]

@router.get("/{document_id}")
def get_document_details(document_id: str, db: Session = Depends(get_db)):
    doc = db.query(GovernmentDocument).filter(GovernmentDocument.id == document_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")

    return {
        "id": doc.id,
        "scheme_code": doc.scheme.code if doc.scheme else None,
        "scheme_title": doc.scheme.title_en if doc.scheme else None,
        "title": doc.title,
        "document_number": doc.document_number,
        "version": doc.version,
        "publication_date": str(doc.publication_date),
        "effective_date": str(doc.effective_date),
        "status": doc.status,
        "superseded_by_id": doc.superseded_by_id,
        "source_url": doc.source_url,
        "file_hash_sha256": doc.file_hash_sha256,
        "authority_issuer": doc.authority_issuer,
        "total_pages": doc.total_pages,
        "chunks_count": len(doc.chunks)
    }

from pathlib import Path

DOCUMENTS_ROOT = (Path(__file__).resolve().parents[4] / "data" / "documents").resolve()

@router.get("/{document_id}/pdf")
def get_pdf_file(document_id: str, db: Session = Depends(get_db)):
    doc = db.query(GovernmentDocument).filter(GovernmentDocument.id == document_id).first()
    if not doc or not doc.file_path:
        raise HTTPException(status_code=404, detail="PDF file not found on server")
    target = Path(doc.file_path).resolve()
    try:
        target.relative_to(DOCUMENTS_ROOT)
    except ValueError:
        raise HTTPException(status_code=403, detail="Invalid document path")
    if not target.exists():
        raise HTTPException(status_code=404, detail="PDF file not found on server")
    return FileResponse(str(target), media_type="application/pdf", filename=target.name)
