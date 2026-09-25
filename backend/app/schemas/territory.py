from datetime import datetime
from pydantic import BaseModel, ConfigDict


class TerritoryResponse(BaseModel):
    id: int
    track_id: int
    area_m2: float
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
