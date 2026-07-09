"""Production FastAPI application entrypoint.

Run locally with:
    uvicorn app.main:app --host 0.0.0.0 --port 8000

Exposes:
    GET  /healthz          - liveness probe
    GET  /readyz            - readiness probe
    POST /api/v1/pipeline/run - runs the code writer/reviewer/refactorer agent pipeline
"""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, status
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import get_settings
from app.middleware import RateLimitMiddleware, RequestIDMiddleware
from app.routers import health, pipeline
from app.services.agent_service import get_agent_service, shutdown_agent_service

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s :: %(message)s",
)
logger = logging.getLogger("app.main")


def _serialize_validation_errors(errors: list) -> list:
    """Converts pydantic validation error dicts into JSON-safe primitives.

    Pydantic v2's ``exc.errors()`` includes a ``ctx`` field that may contain
    non-JSON-serializable objects (e.g. the raised ``ValueError`` instance
    for custom validators). We strip ``ctx`` and stringify anything else
    that isn't already JSON-safe.
    """
    safe_errors = []
    for err in errors:
        safe_err = {k: v for k, v in err.items() if k != "ctx"}
        safe_errors.append(jsonable_encoder(safe_err))
    return safe_errors


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initializes the agent service on startup and closes it on shutdown."""
    settings = get_settings()
    logger.info(
        "Starting %s v%s (env=%s)",
        settings.api_title,
        settings.api_version,
        settings.environment,
    )
    # Eagerly construct the agent service so configuration/credential errors
    # surface immediately at startup rather than on the first request.
    get_agent_service()
    try:
        yield
    finally:
        logger.info("Shutting down %s", settings.api_title)
        await shutdown_agent_service()


def create_app() -> FastAPI:
    """Application factory. Builds and configures the FastAPI instance."""
    settings = get_settings()

    app = FastAPI(
        title=settings.api_title,
        version=settings.api_version,
        description=(
            "Production API exposing a sequential Google ADK agent pipeline "
            "(CodeWriterAgent -> CodeReviewerAgent -> CodeRefactorerAgent)."
        ),
        lifespan=lifespan,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
    )

    # --- Middleware (order matters: outermost added last executes first) ---
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_allow_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.add_middleware(
        RateLimitMiddleware, requests_per_minute=settings.rate_limit_per_minute
    )
    app.add_middleware(RequestIDMiddleware)

    # --- Routers ---
    app.include_router(health.router)
    app.include_router(pipeline.router)

    # --- Exception handlers ---
    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        request_id = getattr(request.state, "request_id", None)
        errors = _serialize_validation_errors(exc.errors())
        logger.warning("[%s] Validation error: %s", request_id, errors)
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            content={
                "error": "validation_error",
                "detail": errors,
                "request_id": request_id,
            },
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(
        request: Request, exc: Exception
    ) -> JSONResponse:
        request_id = getattr(request.state, "request_id", None)
        logger.exception("[%s] Unhandled exception: %s", request_id, exc)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "error": "internal_server_error",
                "detail": "An unexpected error occurred.",
                "request_id": request_id,
            },
        )

    @app.get("/", tags=["health"], summary="Root")
    async def root():
        return {
            "name": settings.api_title,
            "version": settings.api_version,
            "docs": "/docs",
        }

    return app


app = create_app()