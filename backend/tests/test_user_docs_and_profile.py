import os
import sys

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
BACKEND_DIR = os.path.join(ROOT_DIR, "backend")
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.deps import get_db
from app.api.v1 import user_documents as user_docs_mod
from app.core.rate_limit import rate_limiter
from app.db.session import Base
from app.main import app


def _make_client(tmp_path):
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    def override_get_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    user_docs_mod.USER_DOCS_DIR = tmp_path / "user_documents"
    return TestClient(app)


def test_profile_update_change_password_and_private_documents(tmp_path):
    rate_limiter.reset()
    orig_dir = user_docs_mod.USER_DOCS_DIR
    client = _make_client(tmp_path)
    try:
        # Unauthenticated access rejected
        assert client.get("/api/v1/my-documents").status_code == 401
        assert client.patch("/api/v1/auth/me", json={"full_name": "X"}).status_code == 401

        # Register two users
        r1 = client.post("/api/v1/auth/register", json={
            "email": "priya@example.com",
            "password": "PriyaPassword!1",
            "full_name": "Priya M",
            "preferred_language": "ta",
        })
        assert r1.status_code == 200
        tok1 = r1.json()["access_token"]
        assert r1.json()["user"]["created_at"] is not None

        r2 = client.post("/api/v1/auth/register", json={
            "email": "arjun@example.com",
            "password": "ArjunPassword!1",
            "full_name": "Arjun K",
            "preferred_language": "en",
        })
        assert r2.status_code == 200
        tok2 = r2.json()["access_token"]

        # Update profile
        r_upd = client.patch(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {tok1}"},
            json={"full_name": "Priya Murugan", "preferred_language": "en"},
        )
        assert r_upd.status_code == 200
        assert r_upd.json()["full_name"] == "Priya Murugan"
        assert r_upd.json()["preferred_language"] == "en"

        # Change password (wrong current rejected, valid accepted)
        assert client.post(
            "/api/v1/auth/change-password",
            headers={"Authorization": f"Bearer {tok1}"},
            json={"current_password": "WrongPassword", "new_password": "NewPriyaPassword!2"},
        ).status_code == 400
        assert client.post(
            "/api/v1/auth/change-password",
            headers={"Authorization": f"Bearer {tok1}"},
            json={"current_password": "PriyaPassword!1", "new_password": "NewPriyaPassword!2"},
        ).status_code == 200
        assert client.post("/api/v1/auth/login", json={"email": "priya@example.com", "password": "NewPriyaPassword!2"}).status_code == 200

        # Upload rejected for bad extension & magic-byte mismatch
        assert client.post(
            "/api/v1/my-documents/upload",
            headers={"Authorization": f"Bearer {tok1}"},
            files={"file": ("malware.exe", b"MZtest", "application/octet-stream")},
        ).status_code == 400
        assert client.post(
            "/api/v1/my-documents/upload",
            headers={"Authorization": f"Bearer {tok1}"},
            files={"file": ("fake.pdf", b"not-a-pdf", "application/pdf")},
        ).status_code == 400

        # Upload valid PDF
        pdf_bytes = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\n%%EOF\n"
        r_up = client.post(
            "/api/v1/my-documents/upload",
            headers={"Authorization": f"Bearer {tok1}"},
            files={"file": ("Income_Certificate.pdf", pdf_bytes, "application/pdf")},
        )
        assert r_up.status_code == 201
        doc_id = r_up.json()["id"]
        assert r_up.json()["original_filename"] == "Income_Certificate.pdf"

        # List, download, cross-user isolation, delete
        assert len(client.get("/api/v1/my-documents", headers={"Authorization": f"Bearer {tok1}"}).json()) == 1
        assert len(client.get("/api/v1/my-documents", headers={"Authorization": f"Bearer {tok2}"}).json()) == 0
        assert client.get(f"/api/v1/my-documents/{doc_id}/download", headers={"Authorization": f"Bearer {tok2}"}).status_code == 403
        assert client.delete(f"/api/v1/my-documents/{doc_id}", headers={"Authorization": f"Bearer {tok2}"}).status_code == 403

        r_dl = client.get(f"/api/v1/my-documents/{doc_id}/download", headers={"Authorization": f"Bearer {tok1}"})
        assert r_dl.status_code == 200 and r_dl.content == pdf_bytes

        r_del = client.delete(f"/api/v1/my-documents/{doc_id}", headers={"Authorization": f"Bearer {tok1}"})
        assert r_del.status_code == 200
        assert len(client.get("/api/v1/my-documents", headers={"Authorization": f"Bearer {tok1}"}).json()) == 0
    finally:
        user_docs_mod.USER_DOCS_DIR = orig_dir
        app.dependency_overrides.clear()
        rate_limiter.reset()
