from datetime import datetime
from typing import Literal
from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: Literal["healthy", "degraded", "unhealthy"] = Field(
        ..., description="Overall service operational status"
    )
    database: Literal["connected", "disconnected"] = Field(
        ..., description="Database connection health state"
    )
    version: str = Field(..., description="API version")
    environment: str = Field(..., description="Application environment")
    timestamp: datetime = Field(..., description="Timestamp of health check")

    model_config = {
        "json_schema_extra": {
            "example": {
                "status": "healthy",
                "database": "connected",
                "version": "0.1.0",
                "environment": "development",
                "timestamp": "2026-11-26T21:30:00Z",
            }
        }
    }
