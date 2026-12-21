from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict


class GameEventResponse(BaseModel):
    id: int
    user_id: int
    username: Optional[str] = None
    event_type: str
    target_user_id: Optional[int] = None
    target_username: Optional[str] = None
    territory_id: Optional[int] = None
    track_id: Optional[int] = None
    area_m2: Optional[float] = None
    title: str
    details: Optional[str] = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
