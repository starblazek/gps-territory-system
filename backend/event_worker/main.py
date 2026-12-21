import logging
import signal
import threading
from typing import Callable, Optional

import psycopg
from psycopg import sql
from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.database import SessionLocal, database_url
from app.events import GAME_EVENTS_CHANNEL, GameEventPayload
from app.models.game_event import GameEvent

logger = logging.getLogger("event_worker")


def to_psycopg_dsn(url: str) -> str:
    """Convert a SQLAlchemy postgresql+psycopg URL to a plain psycopg DSN."""
    if url.startswith("postgresql+psycopg://"):
        return "postgresql://" + url.removeprefix("postgresql+psycopg://")
    return url


def handle_notification(db: Session, payload: str) -> Optional[GameEvent]:
    """Validate a JSON event payload and persist it to ``game_events``."""
    try:
        data = GameEventPayload.model_validate_json(payload)
    except ValidationError as exc:
        logger.warning("Skipping invalid notification payload: %s | raw=%r", exc, payload)
        return None

    event = GameEvent(
        user_id=data.user_id,
        event_type=data.event_type,
        target_user_id=data.target_user_id,
        territory_id=data.territory_id,
        track_id=data.track_id,
        area_m2=data.area_m2,
        title=data.title,
        details=data.details,
        created_at=data.created_at,
    )

    try:
        db.add(event)
        db.commit()
        db.refresh(event)
    except SQLAlchemyError:
        db.rollback()
        logger.exception("Failed to persist event '%s' for user_id=%s", data.event_type, data.user_id)
        return None

    logger.info(
        "[EVENT #%s] type=%s user_id=%s target_user_id=%s territory_id=%s track_id=%s area_m2=%s title=%r",
        event.id,
        event.event_type,
        event.user_id,
        event.target_user_id,
        event.territory_id,
        event.track_id,
        event.area_m2,
        event.title,
    )
    return event


def _persist_with_session(
    payload: str,
    session_factory: Callable[[], Session],
) -> Optional[GameEvent]:
    db = session_factory()
    try:
        return handle_notification(db, payload)
    finally:
        db.close()


def run_worker(
    *,
    db_url: str = database_url,
    channel: str = GAME_EVENTS_CHANNEL,
    session_factory: Callable[[], Session] = SessionLocal,
    poll_timeout_s: float = 1.0,
    max_reconnect_delay_s: float = 30.0,
    stop_event: Optional[threading.Event] = None,
) -> None:
    """Listen to a PostgreSQL NOTIFY channel and store incoming events."""
    shutdown = stop_event or threading.Event()
    dsn = to_psycopg_dsn(db_url)
    reconnect_delay_s = 1.0

    while not shutdown.is_set():
        try:
            with psycopg.connect(dsn, autocommit=True) as conn:
                conn.execute(sql.SQL("LISTEN {}").format(sql.Identifier(channel)))
                reconnect_delay_s = 1.0
                logger.info("Event worker connected and listening on channel '%s'", channel)

                while not shutdown.is_set():
                    for notify in conn.notifies(timeout=poll_timeout_s):
                        logger.debug(
                            "Received NOTIFY pid=%s channel=%s payload=%s",
                            notify.pid,
                            notify.channel,
                            notify.payload,
                        )
                        _persist_with_session(notify.payload, session_factory)
                        if shutdown.is_set():
                            break
        except (psycopg.OperationalError, psycopg.InterfaceError) as exc:
            if shutdown.is_set():
                break
            logger.warning(
                "Database listener connection lost (%s); reconnecting in %.1fs...",
                exc,
                reconnect_delay_s,
            )
            shutdown.wait(reconnect_delay_s)
            reconnect_delay_s = min(reconnect_delay_s * 2, max_reconnect_delay_s)

    logger.info("Event worker stopped cleanly")


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    stop_event = threading.Event()

    def _handle_signal(signum: int, _frame: object) -> None:
        logger.info("Received signal %s, shutting down...", signum)
        stop_event.set()

    signal.signal(signal.SIGINT, _handle_signal)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, _handle_signal)

    run_worker(stop_event=stop_event)


if __name__ == "__main__":
    main()
