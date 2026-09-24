from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas.track import TrackCreate, TrackResponse
from app.schemas.track_point import TrackPointCreate, TrackPointResponse
from app.services.track_service import create_track, add_track_point

router = APIRouter(prefix="/tracks", tags=["tracks"])


@router.post("", response_model=TrackResponse, status_code=status.HTTP_201_CREATED)
def api_create_track(
    track_in: TrackCreate,
    db: Session = Depends(get_db),
) -> TrackResponse:
    """Create a new GPS track."""
    return create_track(db=db, track_in=track_in)


@router.post("/{track_id}/points", response_model=TrackPointResponse, status_code=status.HTTP_201_CREATED)
def api_add_track_point(
    track_id: int,
    point_in: TrackPointCreate,
    db: Session = Depends(get_db),
) -> TrackPointResponse:
    """Add a GPS point to an existing track in PostGIS (geometry Point, SRID 4326)."""
    return add_track_point(db=db, track_id=track_id, point_in=point_in)
