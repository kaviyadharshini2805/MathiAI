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
from app.core.rate_limit import rate_limiter
from app.db.session import Base
from app.main import app
from app.models.conversation import Conversation, ChatMessage


def _make_isolated_client():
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


def test_register_login_me_and_conversation_ownership():
    rate_limiter.reset()
    client, Session = _make_isolated_client()
    try:
        # 1. Short password rejected
        r_short = client.post("/api/v1/auth/register", json={
            "email": "a@example.com",
            "password": "short",
            "full_name": "Alice",
            "preferred_language": "en",
        })
        assert r_short.status_code == 422

        # 2. First user gets admin role
        r_reg1 = client.post("/api/v1/auth/register", json={
            "email": "alice@example.com",
            "password": "AliceStrongPassword!1",
            "full_name": "Alice Admin",
            "preferred_language": "en",
        })
        assert r_reg1.status_code == 200
        tok1 = r_reg1.json()["access_token"]
        u1 = r_reg1.json()["user"]
        assert u1["role"] == "admin"

        # 3. Duplicate email rejected
        r_dup = client.post("/api/v1/auth/register", json={
            "email": "alice@example.com",
            "password": "AnotherStrongPassword!1",
            "full_name": "Alice 2",
        })
        assert r_dup.status_code == 400

        # 4. Second user gets citizen role (cannot access admin endpoints)
        r_reg2 = client.post("/api/v1/auth/register", json={
            "email": "bob@example.com",
            "password": "BobStrongPassword!1",
            "full_name": "Bob Citizen",
            "preferred_language": "ta",
        })
        assert r_reg2.status_code == 200
        tok2 = r_reg2.json()["access_token"]
        u2 = r_reg2.json()["user"]
        assert u2["role"] == "citizen"

        # 5. /me & login
        r_me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {tok2}"})
        assert r_me.status_code == 200 and r_me.json()["email"] == "bob@example.com"
        assert client.get("/api/v1/auth/me").status_code == 401

        r_login = client.post("/api/v1/auth/login", json={"email": "bob@example.com", "password": "BobStrongPassword!1"})
        assert r_login.status_code == 200
        assert client.post("/api/v1/auth/login", json={"email": "bob@example.com", "password": "wrong"}).status_code == 401

        # 6. Conversations require auth and enforce ownership
        assert client.get("/api/v1/chat/conversations").status_code == 401
        db = Session()
        convo = Conversation(id="c-bob-1", user_id=u2["id"], title="Bob's chat", language="ta")
        db.add(convo)
        db.add(ChatMessage(conversation_id="c-bob-1", sender="user", content="Secret question", query_language="en", response_language="ta"))
        db.commit()
        db.close()

        assert client.get("/api/v1/chat/conversations/c-bob-1").status_code == 401
        r_bob_list = client.get("/api/v1/chat/conversations", headers={"Authorization": f"Bearer {tok2}"})
        assert r_bob_list.status_code == 200 and len(r_bob_list.json()) == 1
        assert client.get("/api/v1/chat/conversations/c-bob-1", headers={"Authorization": f"Bearer {tok2}"}).status_code == 200

        # Third citizen cannot view Bob's conversation
        r_reg3 = client.post("/api/v1/auth/register", json={
            "email": "eve@example.com",
            "password": "EveStrongPassword!1",
            "full_name": "Eve Citizen",
        })
        tok3 = r_reg3.json()["access_token"]
        assert client.get("/api/v1/chat/conversations/c-bob-1", headers={"Authorization": f"Bearer {tok3}"}).status_code == 403
        assert client.get("/api/v1/chat/conversations/c-bob-1", headers={"Authorization": f"Bearer {tok1}"}).status_code == 200  # admin allowed
    finally:
        app.dependency_overrides.clear()
        rate_limiter.reset()
