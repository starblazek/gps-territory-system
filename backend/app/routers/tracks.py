from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import current_user_dependency
from app.models.user import User
from app.schemas.track import TrackCreate, TrackResponse, TrackSummaryResponse, TrackSegmentResponse, TrackValidationResponse, TrackFeaturesResponse
from app.schemas.track_point import TrackPointCreate, TrackPointResponse, TrackPointBatchCreate
from app.services.track_service import create_track, add_track_point, finish_track, get_track_summary

router = APIRouter(prefix="/tracks", tags=["tracks"])


@router.get("", response_model=list[TrackResponse])
def api_get_tracks(
    db: Session = Depends(get_db),
    user: User = Depends(current_user_dependency),
) -> list[TrackResponse]:
    """Get all tracks for current user."""
    from app.models.track import Track
    return db.query(Track).filter(Track.user_id == user.id).order_by(Track.id.desc()).all()


@router.post("", response_model=TrackResponse, status_code=status.HTTP_201_CREATED)
def api_create_track(
    track_in: TrackCreate,
    db: Session = Depends(get_db),
    user: User = Depends(current_user_dependency),
) -> TrackResponse:
    """Create a new GPS track."""
    return create_track(db=db, track_in=track_in, user=user)


@router.post("/{track_id}/points", response_model=TrackPointResponse, status_code=status.HTTP_201_CREATED)
def api_add_track_point(
    track_id: int,
    point_in: TrackPointCreate,
    db: Session = Depends(get_db),
    user: User = Depends(current_user_dependency),
) -> TrackPointResponse:
    """Add a GPS point to an existing track. Stored in PostGIS as geometry(Point, 4326)."""
    return add_track_point(db=db, track_id=track_id, point_in=point_in, user=user)


@router.post("/{track_id}/points/batch", status_code=status.HTTP_201_CREATED)
def api_add_track_points_batch(
    track_id: int,
    batch_in: TrackPointBatchCreate,
    db: Session = Depends(get_db),
    user: User = Depends(current_user_dependency),
):
    """Add a batch of GPS points to an existing track in a single transaction."""
    from app.services.track_service import add_track_points_batch
    return add_track_points_batch(db=db, track_id=track_id, batch_in=batch_in, user=user)


@router.post("/{track_id}/finish", response_model=TrackResponse)
def api_finish_track(
    track_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(current_user_dependency),
) -> TrackResponse:
    """
    Finish an active track: set finished_at and build a LineString geometry
    from all TrackPoints ordered by timestamp.
    """
    return finish_track(db=db, track_id=track_id, user=user)


@router.get("/{track_id}/summary", response_model=TrackSummaryResponse)
def api_get_track_summary(
    track_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(current_user_dependency),
) -> TrackSummaryResponse:
    """
    Return summary statistics for a track:
    distance (metres via ST_Length::geography), duration, average speed.
    """
    return get_track_summary(db=db, track_id=track_id, user=user)


@router.get("/{track_id}/segments", response_model=list[TrackSegmentResponse])
def api_get_track_segments(
    track_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(current_user_dependency),
):
    """
    Return calculated segments between consecutive track points.
    Includes distance in meters, time delta in seconds, and speed in m/s.
    """
    from app.services.track_service import get_track_segments
    return get_track_segments(db=db, track_id=track_id, user=user)


@router.get("/{track_id}/validation", response_model=TrackValidationResponse)
def api_get_track_validation(
    track_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(current_user_dependency),
):
    """
    Return an aggregated validation report for a track based on segment rules.
    """
    from app.services.track_service import get_track_validation
    return get_track_validation(db=db, track_id=track_id, user=user)


@router.get("/{track_id}/features", response_model=TrackFeaturesResponse)
def api_get_track_features(
    track_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(current_user_dependency),
):
    """
    Return feature engineering data for the track, suitable for ML dataset generation.
    """
    from app.services.track_features import get_track_features
    return get_track_features(db=db, track_id=track_id, user=user)
