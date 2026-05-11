"""
Metric Schemas
Pydantic models for metrics endpoints
"""

from pydantic import BaseModel
from typing import List, Dict, Any


class SystemMetric(BaseModel):
    """System metric model"""
    service: str
    avg_cpu_usage: float
    avg_memory_mb: float
    avg_packets_processed: int
    avg_latency_ms: float


class AnomalyMetricsResponse(BaseModel):
    """Anomaly metrics response model"""
    time_window_hours: int
    by_type: List[Dict[str, Any]]
    by_severity: List[Dict[str, Any]]
    timeline: List[Dict[str, Any]]


