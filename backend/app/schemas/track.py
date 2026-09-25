from datetime import datetime
from typing import Optional
from pydantic import BaseModel, ConfigDict, Field


class TrackCreate(BaseModel):
    sport_type: str = Field(default="running", max_length=50)


class TrackResponse(BaseModel):
    id: int
    sport_type: str
    status: str
    started_at: datetime
    finished_at: Optional[datetime] = None
    user_id: int

    model_config = ConfigDict(from_attributes=True)


class TrackSummaryResponse(BaseModel):
    """Summary statistics for a finished GPS track."""
    track_id: int
    distance_m: Optional[float] = None
    duration_seconds: Optional[int] = None
    average_speed_mps: Optional[float] = None
    average_speed_kmh: Optional[float] = None
    points_count: int


class TrackSegmentResponse(BaseModel):
    point_from_id: int
    point_to_id: int
    distance_m: float
    time_delta_s: float
    calculated_speed_mps: Optional[float] = None
    issues: list[str] = Field(default_factory=list)


class TrackValidationResponse(BaseModel):
    track_id: int
    points_count: int
    segments_count: int
    total_distance_m: Optional[float] = None
    duration_s: Optional[int] = None
    max_speed_mps: Optional[float] = None
    average_speed_mps: Optional[float] = None
    segments_with_issues: int
    impossible_speed_count: int
    large_time_gap_count: int
    low_accuracy_count: int


class TrackFeaturesResponse(BaseModel):
    track_id: int
    points_count: int
    segments_count: int
    total_distance_m: Optional[float] = None
    duration_s: Optional[int] = None
    average_speed_mps: Optional[float] = None
    max_speed_mps: Optional[float] = None
    average_accuracy_m: Optional[float] = None
    max_accuracy_m: Optional[float] = None
    speed_std_mps: Optional[float] = None
    large_time_gap_count: int
    low_accuracy_count: int
    impossible_speed_count: int
    segments_with_issues: int
