"""Health and readiness endpoints."""

from fastapi import APIRouter

from app.config import get_settings
from app.schemas import HealthResponse

router = APIRouter(tags=["health"])


@router.get("/healthz", response_model=HealthResponse, summary="Liveness check")
async def healthz() -> HealthResponse:
    """Lightweight liveness probe used by orchestrators (k8s, etc.)."""
    settings = get_settings()
    return HealthResponse(
        status="ok", app_name=settings.app_name, version=settings.api_version
    )


@router.get("/readyz", response_model=HealthResponse, summary="Readiness check")
async def readyz() -> HealthResponse:
    """Readiness probe. Returns ok once the app has started serving."""
    settings = get_settings()
    return HealthResponse(
        status="ready", app_name=settings.app_name, version=settings.api_version
    )