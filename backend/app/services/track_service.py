from fastapi import HTTPException, status
from geoalchemy2.elements import WKTElement
from sqlalchemy.orm import Session

from app.models.track import Track
from app.models.track_point import TrackPoint
from app.models.user import User
from app.schemas.track import TrackCreate, TrackResponse
from app.schemas.track_point import TrackPointCreate, TrackPointResponse


def get_or_create_default_user(db: Session, username: str = "default_runner") -> User:
    """Ensure a default user exists for Track creation in Stage 1."""
    user = db.query(User).filter(User.username == username).first()
    if not user:
        user = User(username=username)
        db.add(user)
        db.commit()
        db.refresh(user)
    return user


def create_track(db: Session, track_in: TrackCreate) -> TrackResponse:
    """Create a new track for the default user."""
    user = get_or_create_default_user(db)
    track = Track(
        user_id=user.id,
        sport_type=track_in.sport_type,
    )
    db.add(track)
    db.commit()
    db.refresh(track)

    return TrackResponse(
        id=track.id,
        sport_type=track.sport_type,
        status="active" if track.finished_at is None else "finished",
        started_at=track.started_at,
        finished_at=track.finished_at,
        user_id=track.user_id,
    )


def add_track_point(db: Session, track_id: int, point_in: TrackPointCreate) -> TrackPointResponse:
    """Validate track existence, create PostGIS POINT(longitude latitude) and persist."""
    track = db.query(Track).filter(Track.id == track_id).first()
    if not track:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Track {track_id} not found",
        )

    # PostGIS requires POINT(longitude latitude) order with SRID 4326
    point_geom = WKTElement(f"POINT({point_in.longitude} {point_in.latitude})", srid=4326)

    track_point = TrackPoint(
        track_id=track_id,
        timestamp=point_in.timestamp,
        location=point_geom,
        accuracy=point_in.accuracy,
        speed=point_in.speed,
    )
    db.add(track_point)
    db.commit()
    db.refresh(track_point)

    return TrackPointResponse(
        id=track_point.id,
        track_id=track_point.track_id,
        timestamp=track_point.timestamp,
        longitude=point_in.longitude,
        latitude=point_in.latitude,
        accuracy=track_point.accuracy,
        speed=track_point.speed,
    )
