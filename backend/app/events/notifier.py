from datetime import datetime, timezone
from typing import Optional

from pydantic import BaseModel, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

GAME_EVENTS_CHANNEL = "game_events"
# PostgreSQL NOTIFY payloads are limited to 8000 bytes (UTF-8).
MAX_NOTIFY_PAYLOAD_BYTES = 7500


class GameEventPayload(BaseModel):
    event_type: str = Field(..., min_length=1, max_length=50)
    user_id: int
    title: str = Field(..., min_length=1, max_length=200)
    target_user_id: Optional[int] = None
    territory_id: Optional[int] = None
    track_id: Optional[int] = None
    area_m2: Optional[float] = None
    details: Optional[str] = Field(default=None, max_length=500)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


def notify_game_event(
    db: Session,
    *,
    event_type: str,
    user_id: int,
    title: str,
    target_user_id: Optional[int] = None,
    territory_id: Optional[int] = None,
    track_id: Optional[int] = None,
    area_m2: Optional[float] = None,
    details: Optional[str] = None,
    channel: str = GAME_EVENTS_CHANNEL,
) -> GameEventPayload:
    """Emit a transactional PostgreSQL NOTIFY message on the given channel.

    Must be called inside an active DB transaction before ``db.commit()``:
    PostgreSQL delivers the notification only after commit succeeds, and
    discards it automatically if the transaction rolls back.
    """
    event = GameEventPayload(
        event_type=event_type,
        user_id=user_id,
        title=title[:200],
        target_user_id=target_user_id,
        territory_id=territory_id,
        track_id=track_id,
        area_m2=round(float(area_m2), 2) if area_m2 is not None else None,
        details=details[:500] if details is not None else None,
    )
    payload_json = event.model_dump_json()

    if len(payload_json.encode("utf-8")) > MAX_NOTIFY_PAYLOAD_BYTES:
        raise ValueError(
            f"NOTIFY payload exceeds {MAX_NOTIFY_PAYLOAD_BYTES} UTF-8 bytes"
        )

    db.execute(
        text("SELECT pg_notify(:channel, :payload)"),
        {"channel": channel, "payload": payload_json},
    )
    return event
