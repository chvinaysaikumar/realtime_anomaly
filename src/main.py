"""
FastAPI Main Application
Central API for the anomaly detection system
"""
from fastapi import FastAPI, Request, status, WebSocket
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from starlette.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
import time
import asyncio

# --- Imports for Async Utilities ---
from config.config import get_config_instance
from src.utilities.logging_setup import get_logger, setup_logging
from src.utilities.db_utils import get_database_manager
from src.state.redis_manager import get_redis_manager
from src.utilities.metrics import get_metrics_collector
from src.utilities.kafka_utils import AsyncKafkaProducerManager
from src.api.websocket.realtime import (
    websocket_alerts_endpoint,
    start_alert_consumer,
    stop_alert_consumer
)
from src.api.middleware.rate_limiter import RateLimitMiddleware
from src.api.routes import alerts, models, metrics, health

# Set up logging early
setup_logging()
logger = get_logger(__name__)


# --- Lifespan Function ---
@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Lifespan context manager for startup and shutdown events
    """
    logger.info("=" * 80)
    logger.info("FastAPI Application Starting - Async Initialization")
    logger.info("=" * 80)

    # Startup
    startup_tasks = []

    try:
        config = get_config_instance()
        app.state.config = config
        logger.info("Configuration loaded")

        db_manager = get_database_manager()
        redis_manager = get_redis_manager()
        kafka_producer = AsyncKafkaProducerManager(config)
        metrics_collector = get_metrics_collector()

        app.state.db_manager = db_manager
        app.state.redis_manager = redis_manager
        app.state.kafka_producer = kafka_producer
        app.state.metrics_collector = metrics_collector

        logger.info("Initializing async resources...")
        startup_tasks.append(asyncio.create_task(redis_manager.initialize(config)))
        startup_tasks.append(asyncio.create_task(start_alert_consumer()))

        await asyncio.gather(*startup_tasks)

        logger.info("All async resources initialized successfully")

    except Exception as e:
        logger.critical(f"FATAL: Failed during application startup: {str(e)}", exc_info=True)
        try:
            await stop_alert_consumer()
        except Exception:
            pass
        raise RuntimeError("Application startup failed") from e

    yield # Application runs here

    # Shutdown
    logger.info("=" * 80)
    logger.info("FastAPI Application Shutting Down - Async Cleanup")
    logger.info("=" * 80)

    shutdown_tasks = []
    shutdown_tasks.append(asyncio.create_task(stop_alert_consumer()))

    if hasattr(app.state, 'db_manager') and app.state.db_manager:
        shutdown_tasks.append(asyncio.create_task(app.state.db_manager.close_async()))
    if hasattr(app.state, 'redis_manager') and app.state.redis_manager:
        shutdown_tasks.append(asyncio.create_task(app.state.redis_manager.close()))
    if hasattr(app.state, 'kafka_producer') and app.state.kafka_producer:
        shutdown_tasks.append(asyncio.create_task(app.state.kafka_producer.close()))

    if shutdown_tasks:
        logger.info(f"Waiting for {len(shutdown_tasks)} shutdown tasks...")
        try:
            await asyncio.wait_for(asyncio.gather(*shutdown_tasks, return_exceptions=True), timeout=10.0)
            logger.info("Shutdown complete.")
        except asyncio.TimeoutError:
            logger.warning("Shutdown timeout exceeded.")
        except Exception as e:
            logger.error(f"Error during resource shutdown: {str(e)}", exc_info=True)


# Create FastAPI application
app = FastAPI(
    title="Real-Time Anomaly Detection API",
    description="API for network traffic anomaly detection system",
    version="1.0.0",
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    openapi_url="/api/openapi.json",
    lifespan=lifespan
)


# ============================================================================
# Middleware Configuration
# ============================================================================

config = get_config_instance()
app.add_middleware(
    CORSMiddleware,
    allow_origins=config.security.cors_origins,
    allow_credentials=config.security.cors_allow_credentials,
    allow_methods=config.security.cors_allow_methods,
    allow_headers=config.security.cors_allow_headers,
)

if config.security.rate_limit_enabled:
    app.add_middleware(RateLimitMiddleware)

@app.middleware("http")
async def add_process_time_header(request: Request, call_next):
    start_time = time.time()
    response = await call_next(request)
    process_time = time.time() - start_time
    response.headers["X-Process-Time"] = str(round(process_time * 1000, 2))
    return response


# ============================================================================
# Exception Handlers
# ============================================================================

@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    logger.warning(f"Validation error for {request.url.path}: {exc.errors()}")
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content={"error": "Validation Error", "details": exc.errors()}
    )


@app.exception_handler(Exception)
async def general_exception_handler(request: Request, exc: Exception):
    logger.error(f"Unhandled exception for {request.url.path}: {str(exc)}", exc_info=True)
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"error": "Internal Server Error", "message": "An unexpected error occurred."}
    )


# ============================================================================
# Include Routers
# ---
# FIX: Added '/api' prefix to all routers to match the proxy
# ============================================================================

app.include_router(health.router, prefix="/api", tags=["Health"])
app.include_router(alerts.router, prefix="/api", tags=["Alerts"])
app.include_router(metrics.router, prefix="/api", tags=["Metrics"])
app.include_router(models.router, prefix="/api", tags=["Models"])


# ============================================================================
# Root Endpoints
# ============================================================================

@app.get("/")
async def root():
    return {
        "message": "Welcome to the Real-Time Anomaly Detection API",
        "docs": "/api/docs",
        "status": "running"
    }

@app.websocket("/api/ws/alerts")
async def websocket_alerts_route(websocket: WebSocket):
    await websocket_alerts_endpoint(websocket)

# --- FIX: Added '/api' prefix to match proxy ---
@app.get("/api")
async def api_info():
    return {
        "service": "Real-Time Anomaly Detection API",
        "version": "1.0.0",
        "description": "This API provides anomaly detection, alerting, and metrics monitoring.",
        "routes": [
            "/api/health",
            "/api/health/live",
            "/api/health/ready",
            "/api/alerts",
            "/api/metrics",
            "/api/models"
        ]
    }


# ============================================================================
# Application Entry Point
# ============================================================================

if __name__ == "__main__":
    import uvicorn
    config = get_config_instance()
    app_path = "src.main:app"
    uvicorn.run(
        app_path,
        host=config.api_host,
        port=config.api_port,
        log_level="info",
        reload=config.debug,
        workers=1 if config.debug else config.api_workers,
    )



