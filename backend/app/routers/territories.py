from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import current_user_dependency
from app.models.user import User
from app.schemas.territory import TerritoryResponse
from app.services.territory_service import create_territory_from_track

router = APIRouter(prefix="/tracks", tags=["territories"])


@router.post("/{track_id}/territory", response_model=TerritoryResponse, status_code=status.HTTP_201_CREATED)
def api_create_territory(
    track_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(current_user_dependency),
) -> TerritoryResponse:
    """Create a Virtual Territory from a closed GPS Track."""
    return create_territory_from_track(db=db, track_id=track_id, user=user)
