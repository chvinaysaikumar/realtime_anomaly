"""
Alert Schemas
Pydantic models for alert endpoints
"""

from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
from datetime import datetime


class AlertResponse(BaseModel):
    """Alert response model"""
    alert_id: str
    timestamp: Optional[str]
    severity: str
    title: str
    description: str
    source_ip: Optional[str]
    destination_ip: Optional[str]
    source_port: Optional[int]
    destination_port: Optional[int]
    protocol: Optional[str]
    anomaly_type: Optional[str]
    confidence_score: float
    dfa_violation: bool
    model_name: Optional[str]
    status: str
    metadata: Dict[str, Any] = {}
    tags: List[str] = []
    created_at: Optional[str]
    updated_at: Optional[str] = None


class AlertListResponse(BaseModel):
    """Alert list response model"""
    alerts: List[Dict[str, Any]]
    total: int
    limit: int
    offset: int


class AlertUpdateRequest(BaseModel):
    """Alert update request model"""
    status: Optional[str] = Field(None, description="New status (ACKNOWLEDGED, RESOLVED, FALSE_POSITIVE)")
    acknowledged_by: Optional[str] = Field(None, description="User who acknowledged")
    resolved_by: Optional[str] = Field(None, description="User who resolved")
    resolution_notes: Optional[str] = Field(None, description="Resolution notes")


class AlertStatsResponse(BaseModel):
    """Alert statistics response model"""
    time_window_hours: int
    total_alerts: int
    by_severity: Dict[str, int]
    by_status: Dict[str, int]
    top_source_ips: List[Dict[str, Any]]




