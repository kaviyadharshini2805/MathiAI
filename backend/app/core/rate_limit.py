"""
Sliding-window rate limiter supporting optional Redis backend for multi-worker
deployments (via REDIS_URL), falling back safely to in-memory single-process storage.
"""
import logging
import threading
import time
from collections import defaultdict, deque
from typing import Deque, Dict, Optional, Tuple

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

logger = logging.getLogger(__name__)


class SlidingWindowRateLimiter:
    def __init__(self, redis_url: Optional[str] = None) -> None:
        self._hits: Dict[str, Deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()
        self._redis = None
        if redis_url:
            try:
                import redis
                self._redis = redis.Redis.from_url(redis_url, decode_responses=True, socket_timeout=1.5)
                self._redis.ping()
                logger.info("Rate limiter using shared Redis backend.")
            except Exception as exc:
                logger.warning("Redis unavailable (%s); falling back to in-memory rate limiter.", type(exc).__name__)
                self._redis = None

    def allow(self, key: str, limit: int, window_seconds: int = 60) -> Tuple[bool, int]:
        if self._redis is not None:
            try:
                now = time.time()
                rkey = f"mathiai:rl:{key}"
                pipe = self._redis.pipeline()
                pipe.zremrangebyscore(rkey, 0, now - window_seconds)
                pipe.zcard(rkey)
                _, current_count = pipe.execute()
                if current_count >= limit:
                    oldest = self._redis.zrange(rkey, 0, 0, withscores=True)
                    retry = max(1, int((oldest[0][1] + window_seconds) - now) + 1) if oldest else window_seconds
                    return False, retry
                pipe = self._redis.pipeline()
                pipe.zadd(rkey, {f"{now}:{time.monotonic_ns()}": now})
                pipe.expire(rkey, window_seconds + 5)
                pipe.execute()
                return True, 0
            except Exception as exc:
                logger.warning("Redis rate-limit check failed (%s); falling back to in-memory.", type(exc).__name__)

        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            dq = self._hits[key]
            while dq and dq[0] <= cutoff:
                dq.popleft()
            if len(dq) >= limit:
                retry_after = max(1, int(dq[0] + window_seconds - now) + 1)
                return False, retry_after
            dq.append(now)
            return True, 0

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


rate_limiter = SlidingWindowRateLimiter()


class RateLimitMiddleware(BaseHTTPMiddleware):
    def __init__(
        self,
        app,
        api_prefix: str = "/api/v1",
        auth_limit_per_min: int = 10,
        chat_limit_per_min: int = 30,
        redis_url: Optional[str] = None,
    ) -> None:
        super().__init__(app)
        self.api_prefix = api_prefix.rstrip("/")
        self.auth_prefix = f"{self.api_prefix}/auth"
        self.chat_prefix = f"{self.api_prefix}/chat"
        self.auth_limit = auth_limit_per_min
        self.chat_limit = chat_limit_per_min
        if redis_url and rate_limiter._redis is None:
            rate_limiter.__init__(redis_url=redis_url)

    async def dispatch(self, request: Request, call_next):
        path = request.url.path
        client_ip = request.client.host if request.client else "unknown"

        bucket = None
        limit = None
        if path.startswith(self.auth_prefix):
            bucket = f"auth:{client_ip}"
            limit = self.auth_limit
        elif path.startswith(self.chat_prefix) and request.method == "POST":
            bucket = f"chat:{client_ip}"
            limit = self.chat_limit

        if bucket is not None and limit is not None:
            allowed, retry_after = rate_limiter.allow(bucket, limit=limit, window_seconds=60)
            if not allowed:
                return JSONResponse(
                    status_code=429,
                    content={
                        "detail": "Rate limit exceeded. Please wait before retrying.",
                        "retry_after_seconds": retry_after,
                    },
                    headers={"Retry-After": str(retry_after)},
                )

        return await call_next(request)
