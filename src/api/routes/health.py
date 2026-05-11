"""
Health Check Routes
Endpoints for liveness and readiness probes
"""
from fastapi import APIRouter, Request, status, HTTPException
from typing import Dict, Any
import time
import asyncio

from src.utilities.logging_setup import get_logger
from src.utilities.db_utils import health_check as db_health_check
from src.state.redis_manager import get_redis_manager

logger = get_logger(__name__)
router = APIRouter()


@router.get("/health", status_code=status.HTTP_200_OK)
async def health_check() -> Dict[str, Any]:
    return {
        "status": "healthy",
        "message": "API is running",
        "timestamp": time.time()
    }


@router.get("/health/live", status_code=status.HTTP_200_OK)
async def liveness_check() -> Dict[str, str]:
    return {
        "status": "alive",
        "timestamp": time.time()
    }


@router.get("/health/ready", status_code=status.HTTP_200_OK)
async def readiness_check(request: Request) -> Dict[str, Any]:
    """
    Readiness check – verifies dependencies (DB + Redis)
    """
    checks = {"api": "healthy", "database": "unknown", "redis": "unknown"}
    overall_status = "healthy"
    http_status_code = status.HTTP_200_OK

    # --- Check database ---
    try:
        # --- FIX: Removed 'await' from sync function ---
        db_health = db_health_check()
        checks["database"] = db_health.get("status", "unhealthy")
        if checks["database"] != "healthy":
            overall_status = "degraded"
            http_status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    except Exception as e:
        logger.error(f"Database health check failed: {e}", exc_info=True)
        checks["database"] = "unhealthy"
        overall_status = "unhealthy"
        http_status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    # --- Check Redis asynchronously ---
    try:
        redis_manager = get_redis_manager()
        redis_health = await redis_manager.health_check()
        checks["redis"] = redis_health.get("status", "unhealthy")
        if checks["redis"] != "healthy":
            overall_status = "degraded"
            http_status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    except Exception as e:
        logger.error(f"Redis health check failed: {e}", exc_info=True)
        checks["redis"] = "unhealthy"
        overall_status = "unhealthy"
        http_status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    response_data = {
        "status": overall_status,
        "checks": checks,
        "timestamp": time.time()
    }

    if http_status_code != status.HTTP_200_OK:
        raise HTTPException(status_code=http_status_code, detail=response_data)

    return response_data