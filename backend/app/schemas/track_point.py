from datetime import datetime
from typing import Optional
from pydantic import BaseModel, ConfigDict, Field


class TrackPointCreate(BaseModel):
    latitude: float = Field(..., ge=-90.0, le=90.0, description="Latitude in degrees (-90 to 90)")
    longitude: float = Field(..., ge=-180.0, le=180.0, description="Longitude in degrees (-180 to 180)")
    timestamp: datetime = Field(..., description="Timestamp of the GPS point")
    accuracy: Optional[float] = Field(default=None, ge=0.0, description="Accuracy in meters")
    speed: Optional[float] = Field(default=None, ge=0.0, description="Speed in meters per second")


class TrackPointResponse(BaseModel):
    id: int
    track_id: int
    timestamp: datetime
    latitude: float
    longitude: float
    accuracy: Optional[float] = None
    speed: Optional[float] = None

    model_config = ConfigDict(from_attributes=True)
