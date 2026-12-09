from threading import Lock
from time import monotonic
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import PlainTextResponse


class RateLimitMiddleware(BaseHTTPMiddleware):
    def __init__(self, app, max_requests=120, window_seconds=60):
        super().__init__(app)
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self.requests = {}
        self.lock = Lock()
        self.next_cleanup = 0.0

    async def dispatch(self, request, call_next):
        if request.method in ("GET", "HEAD") and request.url.path == "/health":
            return await call_next(request)
        ip = request.client.host if request.client else "unknown"
        now = monotonic()
        with self.lock:
            if now >= self.next_cleanup:
                self.requests = {key: value for key, value in self.requests.items() if value[0] > now}
                self.next_cleanup = now + self.window_seconds
            expires, count = self.requests.get(ip, (now + self.window_seconds, 0))
            if now >= expires:
                expires, count = now + self.window_seconds, 0
            if count >= self.max_requests:
                return PlainTextResponse("Too Many Requests", status_code=429)
            self.requests[ip] = (expires, count + 1)
        return await call_next(request)
