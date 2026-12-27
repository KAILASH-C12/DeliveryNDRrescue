import logging
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from sqlalchemy import select, text

from app.api import analytics, auth, brands, conversations, eval as eval_router, ndr, sse, webhooks
from app.core.config import get_settings
from app.core.database import SessionLocal, init_db
from app.core.logging import configure_logging, correlation_id_var
from app.core.metrics import HTTP_REQUEST_LATENCY, HTTP_REQUESTS_TOTAL
from app.core.rate_limiter import RateLimitExceeded, SlidingWindowRateLimiter
from app.core.security import hash_password
from app.models.entities import OperatorUser

settings = get_settings()
configure_logging(settings.log_level)
logger = logging.getLogger(__name__)
http_limiter = SlidingWindowRateLimiter(max_requests=settings.http_rate_limit_per_minute, window_seconds=60.0)


def _seed_defaults() -> None:
    db = SessionLocal()
    try:
        admin = db.scalar(select(OperatorUser).where(OperatorUser.username == settings.operations_admin_username))
        if not admin:
            db.add(
                OperatorUser(
                    username=settings.operations_admin_username,
                    display_name="Ritu Malhotra (Ops Lead)",
                    password_hash=hash_password(settings.operations_admin_password),
                    role="admin",
                )
            )
            db.commit()
    finally:
        db.close()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    _seed_defaults()
    logger.info("Application started", extra={"extra_fields": {"env": settings.app_env, "eval_enabled": settings.enable_eval_endpoints}})
    yield


app = FastAPI(
    title=settings.app_name,
    version="1.0.0",
    description="Enterprise AI-powered NDR recovery platform with idempotent Dellivery TMS integration.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_origin_regex=r"^https://delivery-nd-rrescue[a-z0-9\-]*\.vercel\.app$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def correlation_and_metrics_middleware(request: Request, call_next):
    corr_id = request.headers.get("X-Correlation-ID") or str(uuid.uuid4())
    token = correlation_id_var.set(corr_id)
    start = time.monotonic()

    # Basic per-IP HTTP rate limiting (exempt health/metrics/eval)
    path = request.url.path
    if path not in ("/health", "/ready", "/metrics") and not path.startswith("/api/eval/"):
        ip = request.client.host if request.client else "unknown"
        try:
            http_limiter.acquire(ip, block=False)
        except RateLimitExceeded as exc:
            correlation_id_var.reset(token)
            return JSONResponse(status_code=429, content={"detail": "Rate limit exceeded"}, headers={"Retry-After": str(int(exc.retry_after) + 1)})

    try:
        response: Response = await call_next(request)
    except Exception:
        logger.exception("Unhandled server exception")
        correlation_id_var.reset(token)
        return JSONResponse(status_code=500, content={"detail": "Internal server error", "correlation_id": corr_id})

    elapsed = time.monotonic() - start
    # Normalize metric path cardinality
    metric_path = path
    if path.startswith("/api/conversations/") and path.count("/") >= 3:
        parts = path.split("/")
        parts[3] = "{id}"
        metric_path = "/".join(parts)
    elif path.startswith("/api/shipments/"):
        metric_path = "/api/shipments/{awb}"
    elif path.startswith("/api/eval/conversations/") and path.count("/") >= 4:
        metric_path = "/api/eval/conversations/{id}/messages"
    elif path.startswith("/api/chat/"):
        metric_path = "/api/chat/{id}"

    HTTP_REQUESTS_TOTAL.labels(method=request.method, path=metric_path, status=str(response.status_code)).inc()
    HTTP_REQUEST_LATENCY.labels(method=request.method, path=metric_path).observe(elapsed)
    response.headers["X-Correlation-ID"] = corr_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    correlation_id_var.reset(token)
    return response


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "service": settings.app_name, "env": settings.app_env}


@app.get("/ready")
def ready() -> dict:
    db = SessionLocal()
    try:
        db.execute(text("SELECT 1"))
        return {"status": "ready", "database": "ok"}
    finally:
        db.close()


@app.get("/metrics")
def metrics() -> PlainTextResponse:
    return PlainTextResponse(generate_latest().decode("utf-8"), media_type=CONTENT_TYPE_LATEST)


app.include_router(eval_router.router)
app.include_router(auth.router)
app.include_router(ndr.router)
app.include_router(conversations.router)
app.include_router(analytics.router)
app.include_router(brands.router)
app.include_router(webhooks.router)
app.include_router(sse.router)
