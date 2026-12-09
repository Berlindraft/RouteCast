from fastapi import FastAPI

from health.health import register as register_health
from middleware.body_limit import BodyLimitMiddleware
from middleware.compress import CompressAPI
from middleware.rate_limit import RateLimitMiddleware
from middleware.recovery import RecoveryMiddleware
from routecast.routes import register_routes
from routecast.service import Service


def create_app(service=None):
    app = FastAPI(title="RouteCast", docs_url=None, redoc_url=None, openapi_url=None)
    register_health(app)
    app.include_router(register_routes(service if service is not None else Service()))
    app.add_middleware(CompressAPI)
    app.add_middleware(BodyLimitMiddleware)
    app.add_middleware(RateLimitMiddleware)
    app.add_middleware(RecoveryMiddleware)
    return app
