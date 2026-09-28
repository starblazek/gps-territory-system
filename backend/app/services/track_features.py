import statistics
from sqlalchemy.orm import Session
from sqlalchemy import func

from app.models.track_point import TrackPoint
from app.schemas.track import TrackFeaturesResponse
from app.services.track_service import get_track_validation, get_track_segments
from app.models.user import User

def get_track_features(db: Session, track_id: int, user: User | None = None) -> TrackFeaturesResponse:
    # get_track_validation handles the 404 track check and fetches summary metrics + segment issues
    segments = get_track_segments(db=db, track_id=track_id, user=user)
    validation = get_track_validation(db=db, track_id=track_id, user=user, segments=segments)
    
    # Note:
    # - `None` is excluded because speed cannot be calculated when time_delta <= 0.
    # - `0.0` is NOT excluded because a segment with zero distance over non-zero time is a valid physical speed (stationary).
    valid_speeds = [
        s.calculated_speed_mps 
        for s in segments 
        if s.calculated_speed_mps is not None and s.time_delta_s > 0
    ]
    
    # We use sample standard deviation (n-1 degrees of freedom), which requires at least 2 data points.
    if len(valid_speeds) >= 2:
        speed_std_mps = statistics.stdev(valid_speeds)
    else:
        speed_std_mps = None
        
    # Calculate average and max accuracy directly from the DB
    acc_stats = db.query(
        func.avg(TrackPoint.accuracy).label("avg_acc"),
        func.max(TrackPoint.accuracy).label("max_acc")
    ).filter(
        TrackPoint.track_id == track_id,
        TrackPoint.accuracy.isnot(None)
    ).first()
    
    avg_acc = float(acc_stats.avg_acc) if acc_stats.avg_acc is not None else None
    max_acc = float(acc_stats.max_acc) if acc_stats.max_acc is not None else None
    
    return TrackFeaturesResponse(
        track_id=track_id,
        points_count=validation.points_count,
        segments_count=validation.segments_count,
        total_distance_m=validation.total_distance_m,
        duration_s=validation.duration_s,
        average_speed_mps=validation.average_speed_mps,
        max_speed_mps=validation.max_speed_mps,
        average_accuracy_m=avg_acc,
        max_accuracy_m=max_acc,
        speed_std_mps=speed_std_mps,
        large_time_gap_count=validation.large_time_gap_count,
        low_accuracy_count=validation.low_accuracy_count,
        impossible_speed_count=validation.impossible_speed_count,
        segments_with_issues=validation.segments_with_issues,
    )
