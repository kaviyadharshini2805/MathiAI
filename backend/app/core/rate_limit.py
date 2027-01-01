"""
In-memory, single-process sliding-window rate limiter middleware.

LIMITATION: State is stored per Python process in memory and is NOT shared across
multiple workers or server instances. Use a shared store (e.g., Redis) for multi-worker
production deployments.
"""
import threading
import time
from collections import defaultdict, deque
from typing import Deque, Dict, Tuple

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse


class SlidingWindowRateLimiter:
    def __init__(self) -> None:
        self._hits: Dict[str, Deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, key: str, limit: int, window_seconds: int = 60) -> Tuple[bool, int]:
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
    ) -> None:
        super().__init__(app)
        self.api_prefix = api_prefix.rstrip("/")
        self.auth_prefix = f"{self.api_prefix}/auth"
        self.chat_prefix = f"{self.api_prefix}/chat"
        self.auth_limit = auth_limit_per_min
        self.chat_limit = chat_limit_per_min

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
