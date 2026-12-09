from fastapi import APIRouter, Request

from middleware.app_id import require_app_id
from shared.response.response import error
from .handler import Handler


def register_routes(service):
    router = APIRouter(prefix="/api/routecast")
    handler = Handler(service)

    @router.post("/plan")
    async def plan(request: Request):
        mismatch = require_app_id(request, "routecast")
        if mismatch is not None:
            return mismatch
        if request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/json":
            return error(415, "Send Content-Type: application/json.")
        try:
            body = await request.json()
        except (ValueError, UnicodeDecodeError):
            return error(400, "invalid JSON body")
        return await handler.plan(body)

    return router
