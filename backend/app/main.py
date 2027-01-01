from contextlib import asynccontextmanager
import logging
import os

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from app.config import settings
from app.core.logging_config import configure_logging
from app.core.rate_limit import RateLimitMiddleware
from app.db.session import Base, SessionLocal, engine
import app.models  # noqa: F401 — ensure all ORM tables are registered
from app.api.v1 import (
    admin,
    auth,
    chat,
    contradictions,
    documents,
    eligibility,
    schemes,
    user_documents,
)

configure_logging(settings.LOG_LEVEL)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting %s v%s", settings.PROJECT_NAME, settings.VERSION)
    if settings.AUTO_CREATE_TABLES:
        logger.warning("AUTO_CREATE_TABLES=True: running Base.metadata.create_all() (use Alembic in production).")
        Base.metadata.create_all(bind=engine)
    yield
    logger.info("Graceful shutdown complete for %s", settings.PROJECT_NAME)
    engine.dispose()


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
    redoc_url=f"{settings.API_V1_STR}/redoc",
    lifespan=lifespan,
)


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    logger.exception("Unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse(status_code=500, content={"detail": "Internal server error."})


@app.middleware("http")
async def security_headers_middleware(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; "
        "script-src 'self' 'unsafe-inline' 'unsafe-eval' https://cdn.tailwindcss.com https://unpkg.com; "
        "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
        "font-src 'self' https://fonts.gstatic.com; "
        "img-src 'self' data:; "
        "connect-src 'self';"
    )
    return response


# CORS Middleware — restricted to explicitly configured origins
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.BACKEND_CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)

# Rate Limiting Middleware (Redis if REDIS_URL set, else single-process in-memory)
app.add_middleware(
    RateLimitMiddleware,
    api_prefix=settings.API_V1_STR,
    auth_limit_per_min=settings.RATE_LIMIT_AUTH_PER_MIN,
    chat_limit_per_min=settings.RATE_LIMIT_CHAT_PER_MIN,
    redis_url=settings.REDIS_URL,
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
    """Readiness check validating database connectivity, embedder, and vector store."""
    db_ok = False
    try:
        with SessionLocal() as db:
            db.execute(text("SELECT 1"))
            db_ok = True
    except Exception as exc:
        logger.warning("Database health check failed: %s", exc)

    vs_status = chat.chat_service.vector_service.health_check()
    emb_ready = bool(getattr(chat.chat_service.vector_service.embedder, "ready", False))
    all_ok = db_ok and emb_ready and vs_status.get("ready", False)
    payload = {
        "status": "healthy" if all_ok else "degraded",
        "checks": {
            "database": "ok" if db_ok else "unavailable",
            "embedding_model": "ok" if emb_ready else "unavailable",
            "vector_store": vs_status,
        },
    }
    return JSONResponse(status_code=200 if all_ok else 503, content=payload)
