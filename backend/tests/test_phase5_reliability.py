import json
import os
import sys
from datetime import timedelta
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
BACKEND_DIR = os.path.join(ROOT_DIR, "backend")
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from app.api.deps import get_db
from app.api.v1 import user_documents as user_docs_mod
from app.core.rate_limit import rate_limiter
from app.core.security import create_access_token
from app.db.session import Base
from app.main import app
from app.models.scheme import Scheme
from app.services.vector_store.chroma_service import ChromaVectorService


def _isolated_client():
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
    return TestClient(app), TestingSession


def test_schemes_pagination_multilingual_search_and_inactive_404():
    client, Session = _isolated_client()
    try:
        db = Session()
        for idx, (code, active, hi, ta_desc) in enumerate([
            ("SCH_A", True, "छात्रवृत्ति योजना", "தமிழ் கல்வி உதவி"),
            ("SCH_B", True, "किसान सम्मान", "விவசாய நலன்"),
            ("SCH_C", True, "स्वास्थ्य बीमा", "மருத்துவ காப்பீடு"),
            ("SCH_INACTIVE", False, "निष्क्रिय", "செயலில் இல்லை"),
        ]):
            db.add(Scheme(
                code=code,
                title_en=f"Scheme {idx}",
                title_ta=f"திட்டம் {idx}",
                title_hi=hi,
                description_en=f"Description {idx}",
                description_ta=ta_desc,
                category="education",
                jurisdiction="Central",
                department="Dept",
                official_portal_url="https://example.gov.in",
                benefit_summary_en="Benefit",
                benefit_summary_ta="நன்மை",
                is_active=active,
            ))
        db.commit()
        db.close()

        # Pagination works & respects max bound
        page1 = client.get("/api/v1/schemes?limit=2&offset=0").json()
        page2 = client.get("/api/v1/schemes?limit=2&offset=2").json()
        assert len(page1) == 2 and len(page2) == 1
        assert page1[0]["code"] == "SCH_A" and page2[0]["code"] == "SCH_C"
        assert client.get("/api/v1/schemes?limit=101").status_code == 422

        # Multilingual search covers Hindi title & Tamil description
        hi_res = client.get("/api/v1/schemes", params={"search": "किसान"}).json()
        assert [s["code"] for s in hi_res] == ["SCH_B"]
        ta_res = client.get("/api/v1/schemes", params={"search": "மருத்துவ"}).json()
        assert [s["code"] for s in ta_res] == ["SCH_C"]

        # Inactive scheme returns 404, active returns 200
        assert client.get("/api/v1/schemes/SCH_INACTIVE").status_code == 404
        assert client.get("/api/v1/schemes/SCH_MISSING").status_code == 404
        assert client.get("/api/v1/schemes/SCH_A").status_code == 200
    finally:
        app.dependency_overrides.clear()


def test_expired_and_invalid_jwt_return_401():
    client = TestClient(app)
    expired = create_access_token({"sub": "u1", "role": "citizen"}, expires_delta=timedelta(seconds=-5))
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {expired}"}).status_code == 401
    assert client.get("/api/v1/chat/conversations", headers={"Authorization": "Bearer not-a-jwt"}).status_code == 401
    # Even on public/optional-auth route, an explicitly invalid token returns 401
    assert client.post(
        "/api/v1/chat",
        headers={"Authorization": "Bearer garbage.jwt.token"},
        json={"query": "Hello"},
    ).status_code == 401


def test_anonymous_conversation_bound_to_signed_cookie():
    rate_limiter.reset()
    client_a, _ = _isolated_client()
    client_b = TestClient(app)
    try:
        r1 = client_a.post("/api/v1/chat", json={"query": "What is the stipend for Pudhumai Penn?", "preferred_language": "en"})
        assert r1.status_code == 200
        assert "mathiai_anon_sid" in r1.cookies
        cid = r1.json()["conversation_id"]

        # Same anonymous client CAN read its own thread
        assert client_a.get(f"/api/v1/chat/conversations/{cid}").status_code == 200

        # Different anonymous client WITHOUT matching signed cookie gets 403
        assert client_b.get(f"/api/v1/chat/conversations/{cid}").status_code == 403
        assert client_b.post(
            "/api/v1/chat",
            json={"query": "Try hijack", "conversation_id": cid, "preferred_language": "en"},
        ).status_code == 401
    finally:
        app.dependency_overrides.clear()
        rate_limiter.reset()


def test_atomic_upload_cleans_file_on_db_error(tmp_path):
    rate_limiter.reset()
    orig_dir = user_docs_mod.USER_DOCS_DIR
    client, _ = _isolated_client()
    user_docs_mod.USER_DOCS_DIR = tmp_path / "udocs"
    try:
        r_reg = client.post("/api/v1/auth/register", json={
            "email": "atomic@example.com",
            "password": "AtomicPassword!1",
            "full_name": "Atomic Tester",
        })
        tok = r_reg.json()["access_token"]

        # Override DB commit to fail during upload
        from app.models.user_document import UserDocument
        def broken_db():
            db = MagicMock()
            db.query.return_value.filter.return_value.first.return_value = MagicMock(id="u-atomic", role="citizen")
            db.commit.side_effect = RuntimeError("simulated DB failure")
            yield db

        app.dependency_overrides[get_db] = broken_db
        r_fail = client.post(
            "/api/v1/my-documents/upload",
            headers={"Authorization": f"Bearer {tok}"},
            files={"file": ("doc.pdf", b"%PDF-1.4\n%%EOF\n", "application/pdf")},
        )
        assert r_fail.status_code == 500
        # Ensure zero orphaned files remain on disk
        leftovers = list((tmp_path / "udocs").rglob("*")) if (tmp_path / "udocs").exists() else []
        assert all(p.is_dir() for p in leftovers), f"Orphaned upload files left behind: {leftovers}"
    finally:
        user_docs_mod.USER_DOCS_DIR = orig_dir
        app.dependency_overrides.clear()
        rate_limiter.reset()


def test_vector_index_metadata_mismatch_fails_fast(tmp_path):
    svc = object.__new__(ChromaVectorService)
    svc.persist_dir = str(tmp_path)
    svc.col_name = "test_col"
    svc.embedder = MagicMock(model_name="intfloat/multilingual-e5-small", dimension=384)
    svc.collection = MagicMock()
    svc.collection.count.return_value = 5
    meta_file = tmp_path / "test_col.index_meta.json"
    meta_file.write_text(json.dumps({"model_name": "sentence-transformers/all-MiniLM-L6-v2", "dimension": 384, "normalize": True}), encoding="utf-8")

    with pytest.raises(RuntimeError, match="mismatch"):
        svc._verify_or_init_index_metadata()


def test_security_headers_and_unseeded_scheme_abstention():
    rate_limiter.reset()
    client, _ = _isolated_client()
    try:
        h_resp = client.get("/health")
        assert h_resp.headers.get("x-content-type-options") == "nosniff"
        assert h_resp.headers.get("x-frame-options") == "DENY"
        assert "default-src 'self'" in h_resp.headers.get("content-security-policy", "")

        # Low-confidence unseeded query -> abstains cleanly without fabricated citations
        # (Note: under MiniLM 0.38 threshold, generic near-miss state schemes like Ladli Behna
        #  score ~0.54 due to shared welfare phrasing; E5-small migration is tracked separately.)
        r_ood = client.post("/api/v1/chat", json={
            "query": "How do I apply for a passport renewal online?",
            "preferred_language": "en",
        })
        assert r_ood.status_code == 200
        data = r_ood.json()
        assert data["is_abstained"] is True
        assert data["citations"] == []
    finally:
        app.dependency_overrides.clear()
        rate_limiter.reset()
