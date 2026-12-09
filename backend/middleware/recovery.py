import logging
from starlette.middleware.base import BaseHTTPMiddleware
from shared.response.response import error

logger = logging.getLogger("bakend.errors")


class RecoveryMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        try:
            return await call_next(request)
        except Exception:
            logger.exception("unhandled request error")
            return error(500, "internal server error")
