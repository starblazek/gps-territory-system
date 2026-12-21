from fastapi import APIRouter, Depends, Query
from sqlalchemy import or_
from sqlalchemy.orm import Session, aliased

from app.database import get_db
from app.dependencies import current_user_dependency
from app.models.game_event import GameEvent
from app.models.user import User
from app.schemas.game_event import GameEventResponse

router = APIRouter(prefix="/events", tags=["events"])


@router.get("", response_model=list[GameEventResponse])
def api_get_events(
    mine_only: bool = Query(default=False, description="Only events involving current user"),
    event_type: str | None = Query(default=None, description="Filter by event_type"),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    user: User = Depends(current_user_dependency),
) -> list[GameEventResponse]:
    """Return game events processed asynchronously by event_worker."""
    target_user = aliased(User)
    query = (
        db.query(
            GameEvent,
            User.username.label("username"),
            target_user.username.label("target_username"),
        )
        .join(User, GameEvent.user_id == User.id)
        .outerjoin(target_user, GameEvent.target_user_id == target_user.id)
    )

    if mine_only:
        query = query.filter(
            or_(
                GameEvent.user_id == user.id,
                GameEvent.target_user_id == user.id,
            )
        )
    if event_type:
        query = query.filter(GameEvent.event_type == event_type)

    rows = (
        query.order_by(GameEvent.created_at.desc(), GameEvent.id.desc())
        .limit(limit)
        .all()
    )

    return [
        GameEventResponse(
            id=event.id,
            user_id=event.user_id,
            username=username,
            event_type=event.event_type,
            target_user_id=event.target_user_id,
            target_username=target_username,
            territory_id=event.territory_id,
            track_id=event.track_id,
            area_m2=event.area_m2,
            title=event.title,
            details=event.details,
            created_at=event.created_at,
        )
        for event, username, target_username in rows
    ]
