from datetime import datetime
from pydantic import BaseModel, ConfigDict


class TerritoryResponse(BaseModel):
    id: int
    track_id: int
    area_m2: float
    is_mine: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class TerritoryIntersectionResponse(BaseModel):
    territory_a_id: int
    territory_b_id: int
    intersects: bool
    intersection_area_m2: float
    percent_of_a: float
    percent_of_b: float

