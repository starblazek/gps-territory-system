from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas.territory import TerritoryIntersectionResponse
from app.services.territory_analysis import analyze_territory_intersection

router = APIRouter(prefix="/territories", tags=["territories analysis"])


@router.get("/{id_a}/intersection/{id_b}", response_model=TerritoryIntersectionResponse)
def api_analyze_intersection(
    id_a: int,
    id_b: int,
    db: Session = Depends(get_db),
) -> TerritoryIntersectionResponse:
    """Analyze spatial intersection between two virtual territories."""
    return analyze_territory_intersection(db=db, id_a=id_a, id_b=id_b)
