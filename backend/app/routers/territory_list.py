from datetime import datetime
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import current_user_dependency
from app.models.user import User
from app.schemas.territory import TerritoryResponse
from app.services.territory_service import get_territories

router = APIRouter(prefix="/territories", tags=["territories"])


@router.get("", response_model=list[TerritoryResponse])
def api_get_territories(
    time_from: datetime | None = Query(None, alias="from", description="Lower bound for created_at"),
    time_to: datetime | None = Query(None, alias="to", description="Upper bound for created_at"),
    db: Session = Depends(get_db),
    user: User = Depends(current_user_dependency),
) -> list[TerritoryResponse]:
    """Retrieve history of created virtual territories."""
    return get_territories(db=db, time_from=time_from, time_to=time_to, user=user)
