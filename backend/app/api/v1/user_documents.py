import hashlib
import logging
import os
import re
import tempfile
import uuid
from pathlib import Path
from typing import List

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db
from app.models.user import User
from app.models.user_document import UserDocument

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/my-documents", tags=["Private User Documents"])

ROOT_DIR = Path(__file__).resolve().parents[4]
USER_DOCS_DIR = ROOT_DIR / "data" / "user_documents"
MAX_FILE_SIZE_BYTES = 5 * 1024 * 1024  # 5 MB
ALLOWED_TYPES = {
    ".pdf": ("application/pdf", b"%PDF-"),
    ".png": ("image/png", b"\x89PNG\r\n\x1a\n"),
    ".jpg": ("image/jpeg", b"\xff\xd8\xff"),
    ".jpeg": ("image/jpeg", b"\xff\xd8\xff"),
}


def _require_user(current_user: User = Depends(get_current_user)) -> User:
    if not current_user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required")
    return current_user


def _safe_basename(filename: str) -> str:
    base = os.path.basename(filename or "document")
    cleaned = re.sub(r"[^A-Za-z0-9._ -]", "_", base).strip()
    return cleaned[:180] or "document"


def _serialize(doc: UserDocument) -> dict:
    return {
        "id": doc.id,
        "original_filename": doc.original_filename,
        "content_type": doc.content_type,
        "file_size_bytes": doc.file_size_bytes,
        "sha256_hash": doc.sha256_hash,
        "created_at": doc.created_at.isoformat() if doc.created_at else None,
    }


def _user_file_path(user_id: str, stored_filename: str) -> Path:
    base = (USER_DOCS_DIR / user_id).resolve()
    target = (base / stored_filename).resolve()
    if not str(target).startswith(str(base) + os.sep):
        raise HTTPException(status_code=400, detail="Invalid file path")
    return target


@router.get("")
def list_my_documents(
    db: Session = Depends(get_db),
    current_user: User = Depends(_require_user),
) -> List[dict]:
    docs = (
        db.query(UserDocument)
        .filter(UserDocument.user_id == current_user.id)
        .order_by(UserDocument.created_at.desc())
        .all()
    )
    return [_serialize(d) for d in docs]


@router.post("/upload", status_code=status.HTTP_201_CREATED)
async def upload_my_document(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(_require_user),
) -> dict:
    safe_name = _safe_basename(file.filename or "")
    ext = Path(safe_name).suffix.lower()
    if ext not in ALLOWED_TYPES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported file type. Allowed formats: PDF, JPG, JPEG, PNG.",
        )
    expected_mime, magic = ALLOWED_TYPES[ext]

    content = await file.read(MAX_FILE_SIZE_BYTES + 1)
    if len(content) == 0:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")
    if len(content) > MAX_FILE_SIZE_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="File exceeds the 5 MB limit.",
        )
    if not content.startswith(magic):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"File content does not match a valid {ext.lstrip('.').upper()} file.",
        )

    sha256 = hashlib.sha256(content).hexdigest()
    doc_id = str(uuid.uuid4())
    stored_filename = f"{doc_id}{ext}"

    user_dir = (USER_DOCS_DIR / current_user.id).resolve()
    user_dir.mkdir(parents=True, exist_ok=True)
    dest = _user_file_path(current_user.id, stored_filename)
    tmp_path = None
    moved = False
    try:
        # Atomic temp-file write -> replace -> DB commit with rollback cleanup
        with tempfile.NamedTemporaryFile(dir=str(user_dir), prefix=".upload_", suffix=".tmp", delete=False) as tf:
            tmp_path = Path(tf.name)
            tf.write(content)
            tf.flush()
            os.fsync(tf.fileno())
        os.replace(str(tmp_path), str(dest))
        moved = True

        record = UserDocument(
            id=doc_id,
            user_id=current_user.id,
            original_filename=safe_name,
            stored_filename=stored_filename,
            content_type=expected_mime,
            file_size_bytes=len(content),
            sha256_hash=sha256,
        )
        db.add(record)
        db.commit()
        db.refresh(record)
        return _serialize(record)
    except HTTPException:
        raise
    except Exception:
        db.rollback()
        if moved and dest.exists():
            dest.unlink(missing_ok=True)
        elif tmp_path and tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
        logger.exception("Atomic document upload failed; rolled back DB and disk.")
        raise HTTPException(status_code=500, detail="Failed to store document safely.")


@router.get("/{doc_id}/download")
def download_my_document(
    doc_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(_require_user),
):
    doc = db.query(UserDocument).filter(UserDocument.id == doc_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    if doc.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Access denied to this document")

    path = _user_file_path(doc.user_id, doc.stored_filename)
    if not path.exists():
        raise HTTPException(status_code=404, detail="Stored file not found on server")
    return FileResponse(
        path=str(path),
        media_type=doc.content_type,
        filename=doc.original_filename,
    )


@router.delete("/{doc_id}", status_code=status.HTTP_200_OK)
def delete_my_document(
    doc_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(_require_user),
) -> dict:
    doc = db.query(UserDocument).filter(UserDocument.id == doc_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    if doc.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Access denied to this document")

    path = _user_file_path(doc.user_id, doc.stored_filename)
    try:
        db.delete(doc)
        db.commit()
    except Exception:
        db.rollback()
        logger.exception("Failed deleting document metadata; rolled back.")
        raise HTTPException(status_code=500, detail="Failed to delete document.")
    if path.exists():
        try:
            path.unlink()
        except OSError as exc:
            logger.warning("Deleted DB row %s but failed removing file: %s", doc_id, exc)
    return {"deleted": True, "id": doc_id}
