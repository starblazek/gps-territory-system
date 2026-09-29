from datetime import datetime, timezone
from typing import Optional
from pydantic import BaseModel, ConfigDict, Field, field_validator


class TrackPointCreate(BaseModel):
    client_point_id: Optional[str] = Field(default=None, max_length=36, description="Client-generated UUID for idempotency")
    latitude: float = Field(..., ge=-90.0, le=90.0, description="Latitude in degrees (-90 to 90)")
    longitude: float = Field(..., ge=-180.0, le=180.0, description="Longitude in degrees (-180 to 180)")
    timestamp: datetime = Field(..., description="Timestamp of the GPS point")
    accuracy: Optional[float] = Field(default=None, ge=0.0, description="Accuracy in meters")
    speed: Optional[float] = Field(default=None, ge=0.0, description="Speed in meters per second")

    @field_validator("timestamp")
    @classmethod
    def require_aware_utc(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("timestamp must be timezone-aware and expressed in UTC")
        return value.astimezone(timezone.utc)


class TrackPointResponse(BaseModel):
    id: int
    track_id: int
    client_point_id: Optional[str] = None
    timestamp: datetime
    latitude: float
    longitude: float
    accuracy: Optional[float] = None
    speed: Optional[float] = None

    model_config = ConfigDict(from_attributes=True)


class TrackPointBatchCreate(BaseModel):
    points: list[TrackPointCreate] = Field(..., min_length=1, max_length=10000, description="List of GPS points to add")


class TrackPointBatchResponse(BaseModel):
    added_count: int
    point_ids: list[int]
