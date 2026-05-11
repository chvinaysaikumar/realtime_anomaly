"""
Metrics Routes
System metrics and performance endpoints
"""

from fastapi import APIRouter, Query, Request, HTTPException, status
from fastapi.responses import PlainTextResponse
from typing import Dict, Any
from datetime import datetime, timedelta
import asyncio

from src.utilities.logging_setup import get_logger
from src.utilities.db_utils import execute_async_query
from src.utilities.metrics import get_metrics_collector

logger = get_logger(__name__)

router = APIRouter()


@router.get("/metrics", response_class=PlainTextResponse)
async def get_prometheus_metrics(request: Request):
    """
    Prometheus metrics endpoint
    """
    metrics_collector = get_metrics_collector()
    try:
        return metrics_collector.export_metrics()
    except Exception as e:
        logger.error(f"Error exporting Prometheus metrics: {str(e)}", exc_info=True)
        return PlainTextResponse("Error exporting metrics", status_code=500)


@router.get("/metrics/system")
async def get_system_metrics(
        hours: int = Query(1, ge=1, le=24, description="Time window in hours")
):
    """
    Get system performance metrics (Async Corrected)
    """
    try:
        start_time = datetime.utcnow() - timedelta(hours=hours)

        query = """
                SELECT
                    service_name,
                    AVG(cpu_usage) as avg_cpu,
                    AVG(memory_usage_mb) as avg_memory,
                    AVG(packets_processed) as avg_packets,
                    AVG(avg_processing_time_ms) as avg_latency
                FROM system_metrics
                WHERE timestamp >= :start_time
                GROUP BY service_name
                """
        results = await execute_async_query(query, {'start_time': start_time}, fetch_all=True)

        metrics = []
        # --- FIX: Access row elements by integer index ---
        for row in results:
            metrics.append({
                'service': row[0],
                'avg_cpu_usage': round(float(row[1]), 2) if row[1] is not None else 0,
                'avg_memory_mb': round(float(row[2]), 2) if row[2] is not None else 0,
                'avg_packets_processed': int(row[3]) if row[3] is not None else 0,
                'avg_latency_ms': round(float(row[4]), 2) if row[4] is not None else 0
            })
        # --- END FIX ---

        return {
            'time_window_hours': hours,
            'metrics': metrics
        }

    except Exception as e:
        logger.error(f"Error fetching system metrics: {str(e)}", exc_info=True)
        if "UndefinedTableError" in str(e) or "does not exist" in str(e):
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Database schema is missing. The 'system_metrics' table does not exist."
            )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to fetch system metrics"
        )


@router.get("/metrics/anomalies")
async def get_anomaly_metrics(
        hours: int = Query(24, ge=1, le=168)
):
    """
    Get anomaly detection metrics (Async Corrected)
    """
    try:
        start_time = datetime.utcnow() - timedelta(hours=hours)

        type_query = """
                     SELECT anomaly_type, COUNT(*) as count FROM anomaly_detections
                     WHERE timestamp >= :start_time GROUP BY anomaly_type ORDER BY count DESC
                     """
        type_results = await execute_async_query(type_query, {'start_time': start_time}, fetch_all=True)

        severity_query = """
                         SELECT severity::text, COUNT(*) as count FROM anomaly_detections
                         WHERE timestamp >= :start_time GROUP BY severity
                         """
        severity_results = await execute_async_query(severity_query, {'start_time': start_time}, fetch_all=True)

        timeline_query = """
                         SELECT DATE_TRUNC('hour', timestamp) as hour, COUNT(*) as count
                         FROM anomaly_detections WHERE timestamp >= :start_time GROUP BY hour ORDER BY hour
                         """
        timeline_results = await execute_async_query(timeline_query, {'start_time': start_time}, fetch_all=True)

        # --- FIX: Access row elements by integer index ---
        return {
            'time_window_hours': hours,
            'by_type': [{'type': row[0], 'count': row[1]} for row in type_results],
            'by_severity': [{'severity': row[0], 'count': row[1]} for row in severity_results],
            'timeline': [{'hour': row[0].isoformat(), 'count': row[1]} for row in timeline_results]
        }
        # --- END FIX ---

    except Exception as e:
        logger.error(f"Error fetching anomaly metrics: {str(e)}", exc_info=True)
        if "UndefinedTableError" in str(e) or "does not exist" in str(e):
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Database schema is missing. The 'anomaly_detections' table does not exist."
            )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to fetch anomaly metrics"
        )