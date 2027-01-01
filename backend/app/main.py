import os
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from app.config import settings
from app.core.rate_limit import RateLimitMiddleware
from app.db.session import Base, engine
import app.models  # noqa: F401 — ensure all ORM tables are registered
from app.api.v1 import (
    auth,
    schemes,
    chat,
    eligibility,
    contradictions,
    documents,
    user_documents,
    admin
)

Base.metadata.create_all(bind=engine)

app = FastAPI(
    title=settings.PROJECT_NAME,
    version=settings.VERSION,
    description=(
        "Evidence-Grounded Multilingual AI Assistant for authentic government welfare schemes. "
        "Integrates claim-level natural language verification, deterministic eligibility reasoning, "
        "document version tracking, and cross-document contradiction detection."
    ),
    openapi_url=f"{settings.API_V1_STR}/openapi.json",
    docs_url=f"{settings.API_V1_STR}/docs",
    redoc_url=f"{settings.API_V1_STR}/redoc"
)

# CORS Middleware — restricted to explicitly configured origins
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.BACKEND_CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)

# Rate Limiting Middleware (in-memory, single-process)
app.add_middleware(
    RateLimitMiddleware,
    api_prefix=settings.API_V1_STR,
    auth_limit_per_min=settings.RATE_LIMIT_AUTH_PER_MIN,
    chat_limit_per_min=settings.RATE_LIMIT_CHAT_PER_MIN,
)

# API Routers
app.include_router(auth.router, prefix=settings.API_V1_STR)
app.include_router(schemes.router, prefix=settings.API_V1_STR)
app.include_router(chat.router, prefix=settings.API_V1_STR)
app.include_router(eligibility.router, prefix=settings.API_V1_STR)
app.include_router(contradictions.router, prefix=settings.API_V1_STR)
app.include_router(documents.router, prefix=settings.API_V1_STR)
app.include_router(user_documents.router, prefix=settings.API_V1_STR)
app.include_router(admin.router, prefix=settings.API_V1_STR)

# Mount Static Files for direct frontend serving
static_dir = os.path.join(os.path.dirname(__file__), "static")
if os.path.exists(static_dir):
    app.mount("/static", StaticFiles(directory=static_dir), name="static")

    @app.get("/")
    def serve_frontend():
        return FileResponse(os.path.join(static_dir, "index.html"))

@app.get("/health")
def health_check():
    return {"status": "healthy"}
