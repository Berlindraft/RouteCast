import logging

import httpx
from fastapi.responses import JSONResponse
from pydantic import ValidationError

from shared.response.response import error
from .dto import PlanRequest
from .errors import PlanningError

logger = logging.getLogger("bakend.routecast")


class Handler:
    def __init__(self, service):
        self.service = service

    async def plan(self, body):
        try:
            trip = PlanRequest.model_validate(body)
        except ValidationError:
            return error(400, "Enter two locations, a departure with a time zone, a load, and a 10, 25, or 50 mile interval.")
        try:
            payload = await self.service.plan(trip)
            return JSONResponse(payload, headers={"Cache-Control": "no-store"})
        except PlanningError as exc:
            return error(exc.status, str(exc))
        except httpx.TimeoutException as exc:
            logger.warning("RouteCast upstream timed out: host=%s", exc.request.url.host)
            return error(504, "A routing or weather provider timed out. Try again shortly.")
        except httpx.HTTPStatusError as exc:
            logger.warning("RouteCast upstream returned %s: host=%s", exc.response.status_code, exc.request.url.host)
            return error(502, "A routing or weather provider is unavailable. Try again shortly.")
        except httpx.RequestError as exc:
            logger.warning("RouteCast upstream connection failed: host=%s error=%s cause=%s",
                           exc.request.url.host, type(exc).__name__, exc.__cause__)
            return error(502, "A routing or weather provider is unavailable. Try again shortly.")
        except (ValueError, KeyError, TypeError) as exc:
            logger.warning("RouteCast could not interpret upstream data: error=%s detail=%s", type(exc).__name__, exc)
            return error(502, "A routing or weather provider is unavailable. Try again shortly.")
