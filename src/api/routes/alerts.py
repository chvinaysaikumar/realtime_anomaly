"""
Alerts Routes
Endpoints for managing and querying alerts
"""
from fastapi import APIRouter, Query, HTTPException, status, Request
from typing import List, Optional
import json
from datetime import datetime, timedelta
import asyncio

from src.utilities.logging_setup import get_logger
from src.utilities.db_utils import execute_async_query
from src.api.schemas.alert_schema import (
    AlertResponse,
    AlertListResponse,
    AlertUpdateRequest,
    AlertStatsResponse
)

logger = get_logger(__name__)
router = APIRouter()


@router.get("/alerts", response_model=AlertListResponse)
async def get_alerts(
        severity: Optional[str] = Query(None, description="Filter by severity (LOW, MEDIUM, HIGH, CRITICAL)"),
        status_filter: Optional[str] = Query(None, alias="status", description="Filter by status"),
        limit: int = Query(100, ge=1, le=1000, description="Maximum number of results"),
        offset: int = Query(0, ge=0, description="Offset for pagination"),
        start_time: Optional[datetime] = Query(None, description="Start time filter"),
        end_time: Optional[datetime] = Query(None, description="End time filter")
):
    try:
        query = """
                SELECT
                    alert_id, timestamp, severity, title, description,
                    source_ip::text as source_ip,
                    destination_ip::text as destination_ip,
                    source_port, destination_port, protocol::text as protocol,
                    anomaly_type, confidence_score, dfa_violation,
                    status::text as status, tags, created_at
                FROM alerts
                WHERE 1=1
                """
        params = {}

        if severity:
            query += " AND severity = :severity"
            params['severity'] = severity
        if status_filter:
            query += " AND status = :status"
            params['status'] = status_filter
        if start_time:
            query += " AND timestamp >= :start_time"
            params['start_time'] = start_time
        if end_time:
            query += " AND timestamp <= :end_time"
            params['end_time'] = end_time

        query += " ORDER BY timestamp DESC LIMIT :limit OFFSET :offset"
        params['limit'] = limit
        params['offset'] = offset

        results = await execute_async_query(query, params, fetch_all=True)

        alerts = []

        # --- FIX: Access row elements by integer index (row[0], row[1], etc.) ---
        for row in results:
            alerts.append({
                'alert_id': row[0],
                'timestamp': row[1].isoformat() if row[1] else None,
                'severity': row[2],
                'title': row[3],
                'description': row[4],
                'source_ip': row[5],
                'destination_ip': row[6],
                'source_port': row[7],
                'destination_port': row[8],
                'protocol': row[9],
                'anomaly_type': row[10],
                'confidence_score': float(row[11]) if row[11] is not None else 0.0,
                'dfa_violation': row[12],
                'status': row[13],
                'tags': row[14] or [],
                'created_at': row[15].isoformat() if row[15] else None
            })
        # --- END FIX ---

        count_query = "SELECT COUNT(*) FROM alerts WHERE 1=1"
        count_params = {}
        if severity:
            count_query += " AND severity = :severity"
            count_params['severity'] = severity
        if status_filter:
            count_query += " AND status = :status"
            count_params['status'] = status_filter
        if start_time:
            count_query += " AND timestamp >= :start_time"
            count_params['start_time'] = start_time
        if end_time:
            count_query += " AND timestamp <= :end_time"
            count_params['end_time'] = end_time

        total_result = await execute_async_query(count_query, count_params, fetch_one=True)
        total = total_result[0] if total_result else 0

        return {
            'alerts': alerts,
            'total': total,
            'limit': limit,
            'offset': offset
        }

    except Exception as e:
        logger.error(f"Error fetching alerts: {str(e)}", exc_info=True)
        if "UndefinedTableError" in str(e) or "does not exist" in str(e):
            logger.error("CRITICAL: The 'alerts' table does not exist. Please run your database migrations.")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Database schema is missing. The 'alerts' table does not exist."
            )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to fetch alerts: {e}"
        )


@router.get("/alerts/{alert_id}", response_model=AlertResponse)
async def get_alert_by_id(alert_id: str):
    try:
        query = """
                SELECT
                    alert_id, timestamp, severity, title, description,
                    source_ip::text, destination_ip::text,
                    source_port, destination_port, protocol::text,
                    anomaly_type, confidence_score, dfa_violation,
                    model_name, status::text, metadata, tags, created_at, updated_at
                FROM alerts
                WHERE alert_id = :alert_id
                """
        result = await execute_async_query(query, {'alert_id': alert_id}, fetch_one=True)

        if not result:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Alert {alert_id} not found"
            )

        # --- FIX: Access row elements by integer index ---
        metadata_val = result[15]
        metadata = metadata_val if isinstance(metadata_val, (dict, list)) else {}

        return {
            'alert_id': result[0],
            'timestamp': result[1].isoformat() if result[1] else None,
            'severity': result[2],
            'title': result[3],
            'description': result[4],
            'source_ip': result[5],
            'destination_ip': result[6],
            'source_port': result[7],
            'destination_port': result[8],
            'protocol': result[9],
            'anomaly_type': result[10],
            'confidence_score': float(result[11]) if result[11] is not None else 0.0,
            'dfa_violation': result[12],
            'model_name': result[13],
            'status': result[14],
            'metadata': metadata,
            'tags': result[16] or [],
            'created_at': result[17].isoformat() if result[17] else None,
            'updated_at': result[18].isoformat() if result[18] else None
        }
        # --- END FIX ---

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error fetching alert {alert_id}: {str(e)}", exc_info=True)
        if "UndefinedTableError" in str(e) or "does not exist" in str(e):
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Database schema is missing. The 'alerts' table does not exist."
            )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to fetch alert"
        )


@router.patch("/alerts/{alert_id}")
async def update_alert(alert_id: str, update: AlertUpdateRequest):
    try:
        updates = []
        params = {'alert_id': alert_id}

        if update.status:
            updates.append("status = :status")
            params['status'] = update.status
            if update.status == 'ACKNOWLEDGED':
                updates.append("acknowledged_at = CURRENT_TIMESTAMP")
                if update.acknowledged_by:
                    updates.append("acknowledged_by = :acknowledged_by")
                    params['acknowledged_by'] = update.acknowledged_by
            elif update.status == 'RESOLVED':
                updates.append("resolved_at = CURRENT_TIMESTAMP")
                if update.resolved_by:
                    updates.append("resolved_by = :resolved_by")
                    params['resolved_by'] = update.resolved_by

        if not updates:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No updates provided")

        query = f"""
            UPDATE alerts
            SET {', '.join(updates)}, updated_at = CURRENT_TIMESTAMP
            WHERE alert_id = :alert_id
            RETURNING alert_id
        """
        result = await execute_async_query(query, params, fetch_one=True)

        if not result:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Alert {alert_id} not found")

        logger.info(f"Alert {alert_id} updated: {update.status}")
        return {
            'alert_id': alert_id,
            'status': 'updated',
            'message': f"Alert {alert_id} updated successfully"
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error updating alert {alert_id}: {str(e)}", exc_info=True)
        if "UndefinedTableError" in str(e) or "does not exist" in str(e):
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Database schema is missing. The 'alerts' table does not exist."
            )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to update alert"
        )


@router.get("/alerts/stats/summary", response_model=AlertStatsResponse)
async def get_alert_stats(
        hours: int = Query(24, ge=1, le=168, description="Time window in hours")
):
    try:
        start_time = datetime.utcnow() - timedelta(hours=hours)

        severity_query = "SELECT severity::text, COUNT(*) as count FROM alerts WHERE timestamp >= :start_time GROUP BY severity"
        severity_results = await execute_async_query(severity_query, {'start_time': start_time}, fetch_all=True)
        # --- FIX: Access row elements by integer index ---
        severity_counts = {row[0]: row[1] for row in severity_results}

        status_query = "SELECT status::text, COUNT(*) as count FROM alerts WHERE timestamp >= :start_time GROUP BY status"
        status_results = await execute_async_query(status_query, {'start_time': start_time}, fetch_all=True)
        # --- FIX: Access row elements by integer index ---
        status_counts = {row[0]: row[1] for row in status_results}

        total_query = "SELECT COUNT(*) FROM alerts WHERE timestamp >= :start_time"
        total_result = await execute_async_query(total_query, {'start_time': start_time}, fetch_one=True)
        total = total_result[0] if total_result else 0

        top_sources_query = """
                            SELECT source_ip::text, COUNT(*) as count FROM alerts
                            WHERE timestamp >= :start_time GROUP BY source_ip ORDER BY count DESC LIMIT 10
                            """
        top_sources = await execute_async_query(top_sources_query, {'start_time': start_time}, fetch_all=True)

        return {
            'time_window_hours': hours,
            'total_alerts': total,
            'by_severity': severity_counts,
            'by_status': status_counts,
            # --- FIX: Access row elements by integer index ---
            'top_source_ips': [{'ip': row[0], 'count': row[1]} for row in top_sources]
        }
        # --- END FIX ---

    except Exception as e:
        logger.error(f"Error fetching alert stats: {str(e)}", exc_info=True)
        if "UndefinedTableError" in str(e) or "does not exist" in str(e):
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Database schema is missing. The 'alerts' table does not exist."
            )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to fetch alert statistics"
        )


@router.get("/alerts/recent/critical")
async def get_recent_critical_alerts(limit: int = Query(10, ge=1, le=100)):
    try:
        query = """
                SELECT
                    alert_id, timestamp, title, source_ip::text,
                    destination_ip::text, severity::text, status::text
                FROM alerts
                WHERE severity = 'CRITICAL'
                ORDER BY timestamp DESC
                LIMIT :limit
                """
        results = await execute_async_query(query, {'limit': limit}, fetch_all=True)

        # --- FIX: Access row elements by integer index ---
        return {
            'alerts': [
                {
                    'alert_id': row[0],
                    'timestamp': row[1].isoformat() if row[1] else None,
                    'title': row[2],
                    'source_ip': row[3],
                    'destination_ip': row[4],
                    'severity': row[5],
                    'status': row[6]
                }
                for row in results
            ]
        }
        # --- END FIX ---

    except Exception as e:
        logger.error(f"Error fetching critical alerts: {str(e)}", exc_info=True)
        if "UndefinedTableError" in str(e) or "does not exist" in str(e):
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Database schema is missing. The 'alerts' table does not exist."
            )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to fetch critical alerts"
        )