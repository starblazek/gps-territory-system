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
