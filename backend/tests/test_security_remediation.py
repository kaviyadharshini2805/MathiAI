import os
import sys
from unittest.mock import MagicMock, patch

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
BACKEND_DIR = os.path.join(ROOT_DIR, "backend")
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.deps import get_db
from app.core.logging_config import RedactingJSONFormatter
from app.core.rate_limit import rate_limiter
from app.db.session import Base
from app.main import app
from app.models.conversation import ChatMessage, Conversation
from app.services.chat_service import ChatService, _cap_context_window
from app.services.vector_store.chroma_service import VectorSearchResult
from app.services.vector_store.embedder import cleanup_incomplete_hf_blobs, load_sentence_transformer_safe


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


def test_cross_user_conversation_hijacking_blocked():
    rate_limiter.reset()
    client, Session = _isolated_client()
    try:
        r_a = client.post("/api/v1/auth/register", json={
            "email": "usera@example.com",
            "password": "StrongPasswordA!1",
            "full_name": "User A",
            "preferred_language": "en",
        })
        r_b = client.post("/api/v1/auth/register", json={
            "email": "userb@example.com",
            "password": "StrongPasswordB!1",
            "full_name": "User B",
            "preferred_language": "en",
        })
        assert r_a.status_code == 200 and r_b.status_code == 200
        tok_a, uid_a = r_a.json()["access_token"], r_a.json()["user"]["id"]
        tok_b = r_b.json()["access_token"]

        db = Session()
        db.add(Conversation(id="convo-a-1", user_id=uid_a, title="A's private thread", language="en"))
        db.add(ChatMessage(conversation_id="convo-a-1", sender="user", content="Private question", query_language="en", response_language="en"))
        db.commit()
        db.close()

        # User B attempting to hijack User A's conversation via POST /chat -> 403
        r_hijack = client.post(
            "/api/v1/chat",
            headers={"Authorization": f"Bearer {tok_b}"},
            json={"query": "Inject into User A", "conversation_id": "convo-a-1", "preferred_language": "en"},
        )
        assert r_hijack.status_code == 403

        # Unauthenticated attempting to hijack User A's conversation -> 401
        r_anon = client.post(
            "/api/v1/chat",
            json={"query": "Anon inject", "conversation_id": "convo-a-1", "preferred_language": "en"},
        )
        assert r_anon.status_code == 401

        # Missing conversation_id -> 404
        r_missing = client.post(
            "/api/v1/chat",
            headers={"Authorization": f"Bearer {tok_a}"},
            json={"query": "Hello", "conversation_id": "does-not-exist", "preferred_language": "en"},
        )
        assert r_missing.status_code == 404

        # Verify User A's thread was NOT modified
        db = Session()
        msgs = db.query(ChatMessage).filter(ChatMessage.conversation_id == "convo-a-1").all()
        db.close()
        assert len(msgs) == 1

        # Strict payload validation (empty & oversized queries rejected)
        assert client.post("/api/v1/chat", json={"query": "   "}).status_code == 422
        assert client.post("/api/v1/chat", json={"query": "x" * 2500}).status_code == 422
    finally:
        app.dependency_overrides.clear()
        rate_limiter.reset()


def test_unauthenticated_access_rejected_on_protected_routes():
    client = TestClient(app)
    for method, path, kwargs in [
        ("GET", "/api/v1/auth/me", {}),
        ("PATCH", "/api/v1/auth/me", {"json": {"full_name": "Test"}}),
        ("POST", "/api/v1/auth/change-password", {"json": {"current_password": "old", "new_password": "NewPassword!1"}}),
        ("GET", "/api/v1/chat/conversations", {}),
        ("DELETE", "/api/v1/chat/conversations/some-id", {}),
        ("GET", "/api/v1/my-documents", {}),
        ("POST", "/api/v1/my-documents/upload", {"files": {"file": ("a.pdf", b"%PDF-1.4\n", "application/pdf")}}),
        ("GET", "/api/v1/admin/stats", {}),
        ("GET", "/api/v1/admin/evaluation", {}),
    ]:
        resp = client.request(method, path, **kwargs)
        assert resp.status_code == 401, f"{method} {path} returned {resp.status_code}, expected 401"


def test_hf_incomplete_blob_cleanup_and_416_retry(tmp_path):
    blobs = tmp_path / "models--org--demo" / "blobs"
    blobs.mkdir(parents=True)
    inc = blobs / "abc123.incomplete"
    good = blobs / "def456.bin"
    inc.write_bytes(b"partial")
    good.write_bytes(b"complete")

    removed = cleanup_incomplete_hf_blobs("org/demo", cache_dir=str(tmp_path))
    assert removed == 1
    assert not inc.exists()
    assert good.exists()

    # Simulate HTTP 416 once, then succeed on retry
    mock_model = MagicMock()
    with patch("app.services.vector_store.embedder.SentenceTransformer") as st_mock, patch("time.sleep"):
        st_mock.side_effect = [RuntimeError("416 Client Error: Range Not Satisfiable"), mock_model]
        loaded = load_sentence_transformer_safe(
            "org/demo",
            device="cpu",
            local_files_only=False,
            max_retries=3,
            cache_dir=str(tmp_path),
        )
        assert loaded is mock_model
        assert st_mock.call_count == 2


def test_health_readiness_endpoint():
    client = TestClient(app)
    resp = client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "healthy"
    assert body["checks"]["database"] == "ok"
    assert body["checks"]["embedding_model"] == "ok"
    assert body["checks"]["vector_store"]["chunk_count"] > 0


def test_context_cap_and_log_redaction_and_core_rag_flow():
    long_passage = VectorSearchResult(
        chunk_id="c1",
        document_id="d1",
        doc_number="G.O. (Ms) No. 12",
        scheme_code="TN_PUDHUMAI_PENN",
        scheme_title="Pudhumai Penn",
        page_number=1,
        content="A" * 5000,
        score=0.9,
        effective_date="2022-09-05",
        status="active",
        source_url="https://www.tn.gov.in",
    )
    capped = _cap_context_window([long_passage, long_passage])
    assert len(capped) == 1 and len(capped[0].content) <= 1205

    # Redaction strips Bearer tokens & API keys from logs
    import logging
    fmt = RedactingJSONFormatter()
    rec = logging.LogRecord("test", logging.INFO, "", 1, "Authorization: Bearer abc.def.ghi key=AIzaSy123456789012345678901234", (), None)
    rendered = fmt.format(rec)
    assert "abc.def.ghi" not in rendered and "AIzaSy" not in rendered and "[REDACTED]" in rendered

    # Core RAG flow gracefully falls back when primary LLM raises
    client, _ = _isolated_client()
    try:
        from app.api.v1 import chat as chat_api
        orig_llm = chat_api.chat_service.llm_provider
        broken = MagicMock()
        broken.generate_response.side_effect = RuntimeError("quota exceeded")
        chat_api.chat_service.llm_provider = broken
        try:
            r = client.post("/api/v1/chat", json={"query": "What is the monthly stipend for Pudhumai Penn?", "preferred_language": "en"})
            assert r.status_code == 200
            data = r.json()
            assert data["is_abstained"] is False
            assert len(data["citations"]) >= 1
        finally:
            chat_api.chat_service.llm_provider = orig_llm
    finally:
        app.dependency_overrides.clear()
