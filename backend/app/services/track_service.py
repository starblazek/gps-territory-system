from datetime import datetime, timezone
from typing import Optional

from fastapi import HTTPException, status
from geoalchemy2.elements import WKTElement
from geoalchemy2 import functions as geo_func
from sqlalchemy.orm import Session
from sqlalchemy import func, text
from sqlalchemy.exc import IntegrityError

from app.events import notify_game_event
from app.models.track import Track
from app.models.track_point import TrackPoint
from app.models.user import User
from app.schemas.track import TrackCreate, TrackResponse, TrackSummaryResponse
from app.schemas.track_point import TrackPointCreate, TrackPointResponse


def get_or_create_default_user(db: Session, username: str = "default_runner") -> User:
    """Ensure a default user exists for Track creation in Stage 1."""
    user = db.query(User).filter(User.username == username).first()
    if not user:
        user = User(username=username)
        db.add(user)
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            user = db.query(User).filter(User.username == username).one()
        else:
            db.refresh(user)
    return user


def create_track(db: Session, track_in: TrackCreate, user: User | None = None) -> TrackResponse:
    """Create a new track for the default user."""
    user = user or get_or_create_default_user(db)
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


def add_track_point(db: Session, track_id: int, point_in: TrackPointCreate, user: User | None = None) -> TrackPointResponse:
    """Validate track existence, create PostGIS POINT(longitude latitude) and persist."""
    query = db.query(Track).filter(Track.id == track_id)
    if user is not None:
        query = query.filter(Track.user_id == user.id)
    track = query.with_for_update().first()
    if not track:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Track {track_id} not found",
        )

    if track.finished_at is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Track {track_id} is already finished")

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


def add_track_points_batch(db: Session, track_id: int, batch_in: "TrackPointBatchCreate", user: User | None = None) -> "TrackPointBatchResponse":
    from app.schemas.track_point import TrackPointBatchResponse
    from sqlalchemy.dialects.postgresql import insert
    
    query = db.query(Track).filter(Track.id == track_id)
    if user is not None:
        query = query.filter(Track.user_id == user.id)
    track = query.with_for_update().first()
    if not track:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Track {track_id} not found",
        )

    if track.finished_at is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Track {track_id} is already finished")

    track_points_data = []
    for point_in in batch_in.points:
        point_geom = WKTElement(f"POINT({point_in.longitude} {point_in.latitude})", srid=4326)
        track_points_data.append({
            "track_id": track_id,
            "client_point_id": point_in.client_point_id,
            "timestamp": point_in.timestamp,
            "location": point_geom,
            "accuracy": point_in.accuracy,
            "speed": point_in.speed,
        })

    if not track_points_data:
        return TrackPointBatchResponse(added_count=0, point_ids=[])

    stmt = insert(TrackPoint).values(track_points_data)
    stmt = stmt.on_conflict_do_nothing(
        constraint="uq_track_id_client_point_id"
    ).returning(TrackPoint.id)

    result = db.execute(stmt)
    inserted_ids = [row[0] for row in result.fetchall()]
    db.commit()

    client_ids = [p["client_point_id"] for p in track_points_data if p["client_point_id"] is not None]
    all_ids = list(inserted_ids)
    
    if client_ids:
        existing_points_query = db.query(TrackPoint.id).filter(
            TrackPoint.track_id == track_id,
            TrackPoint.client_point_id.in_(client_ids)
        )
        if inserted_ids:
            existing_points_query = existing_points_query.filter(TrackPoint.id.notin_(inserted_ids))
            
        existing_points = existing_points_query.all()
        all_ids.extend([p[0] for p in existing_points])

    return TrackPointBatchResponse(
        added_count=len(inserted_ids),
        point_ids=all_ids
    )



def finish_track(db: Session, track_id: int, user: User | None = None) -> TrackResponse:
    """
    Finish a track: set finished_at, build a LineString from all TrackPoints
    ordered by timestamp, and persist the geometry to tracks.geometry.
    """
    query = db.query(Track).filter(Track.id == track_id)
    if user is not None:
        query = query.filter(Track.user_id == user.id)
    track = query.with_for_update().first()
    if not track:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Track {track_id} not found",
        )
    if track.finished_at is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Track {track_id} is already finished",
        )

    points = (
        db.query(TrackPoint)
        .filter(TrackPoint.track_id == track_id)
        .order_by(TrackPoint.timestamp.asc(), TrackPoint.id.asc())
        .all()
    )

    if points:
        track.started_at = points[0].timestamp
        track.finished_at = points[-1].timestamp
    else:
        track.finished_at = datetime.now(timezone.utc)

    if len(points) >= 2:
        db.execute(text("""
            UPDATE tracks
            SET geometry = (
                SELECT ST_SetSRID(ST_MakeLine(location ORDER BY timestamp ASC, id ASC), 4326)
                FROM track_points
                WHERE track_id = :tid
            )
            WHERE id = :tid
        """), {"tid": track_id})

    notify_game_event(
        db,
        event_type="track_completed",
        user_id=track.user_id,
        track_id=track.id,
        title=f"Завершён трек #{track.id}",
        details=f"Вид активности: {track.sport_type}, точек: {len(points)}",
    )

    db.commit()
    db.refresh(track)

    return TrackResponse(
        id=track.id,
        sport_type=track.sport_type,
        status="finished",
        started_at=track.started_at,
        finished_at=track.finished_at,
        user_id=track.user_id,
    )


def get_track_summary(db: Session, track_id: int, user: User | None = None) -> TrackSummaryResponse:
    """
    Calculate summary statistics for a track:
    - distance_m via ST_Length(geometry::geography) — geodesic distance in metres
    - duration_seconds from finished_at - started_at
    - average_speed_mps and average_speed_kmh

    Notes on distance calculation:
    SRID 4326 stores coordinates in degrees (WGS-84). Calling ST_Length() on a
    geometry column returns degrees, not metres. Casting to ::geography makes
    PostGIS use a spheroidal earth model (default: WGS-84) and returns metres.
    This is the correct geodesic approach for GPS data on Stage 2.
    """
    query = db.query(Track).filter(Track.id == track_id)
    if user is not None:
        query = query.filter(Track.user_id == user.id)
    track = query.first()
    if not track:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Track {track_id} not found",
        )

    points_count: int = (
        db.query(func.count(TrackPoint.id))
        .filter(TrackPoint.track_id == track_id)
        .scalar()
    ) or 0

    # Distance: use ST_Length on geography cast for geodesic metres.
    # geometry is already SRID 4326; casting to ::geography switches PostGIS
    # from planar (degree) calculation to spheroidal (WGS-84, metres).
    distance_m: Optional[float] = None
    if track.geometry is not None:
        raw_distance = db.execute(
            text("SELECT ST_Length(geometry::geography) FROM tracks WHERE id = :tid"),
            {"tid": track_id},
        ).scalar()
        if raw_distance is not None:
            distance_m = round(float(raw_distance), 2)

    # Duration
    duration_seconds: Optional[int] = None
    if track.finished_at is not None and track.started_at is not None:
        delta = track.finished_at - track.started_at
        duration_seconds = int(delta.total_seconds())

    # Speed — only meaningful when both distance and duration are positive
    average_speed_mps: Optional[float] = None
    average_speed_kmh: Optional[float] = None
    if (
        distance_m is not None
        and duration_seconds is not None
        and duration_seconds > 0
    ):
        average_speed_mps = round(distance_m / duration_seconds, 2)
        average_speed_kmh = round(average_speed_mps * 3.6, 2)

    return TrackSummaryResponse(
        track_id=track_id,
        distance_m=distance_m,
        duration_seconds=duration_seconds,
        average_speed_mps=average_speed_mps,
        average_speed_kmh=average_speed_kmh,
        points_count=points_count,
    )


MAX_SPEED_MPS = 15.0
MAX_TIME_GAP_S = 30.0
MAX_ACCURACY_M = 50.0


def get_track_segments(db: Session, track_id: int, user: User | None = None) -> list:
    from app.schemas.track import TrackSegmentResponse

    query = db.query(Track).filter(Track.id == track_id)
    if user is not None:
        query = query.filter(Track.user_id == user.id)
    track = query.first()
    if not track:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Track {track_id} not found",
        )

    # Calculate segments purely in DB using Window Functions + PostGIS
    query = text("""
        WITH point_pairs AS (
            SELECT
                id AS point_from_id,
                timestamp,
                accuracy AS point_from_accuracy,
                LEAD(id) OVER w AS point_to_id,
                LEAD(accuracy) OVER w AS point_to_accuracy,
                ST_Distance(
                    location::geography,
                    (LEAD(location) OVER w)::geography
                ) AS distance_m,
                EXTRACT(EPOCH FROM (LEAD(timestamp) OVER w - timestamp)) AS time_delta_s
            FROM track_points
            WHERE track_id = :tid
            WINDOW w AS (ORDER BY timestamp ASC, id ASC)
        )
        SELECT
            point_from_id,
            point_to_id,
            distance_m,
            time_delta_s,
            point_from_accuracy,
            point_to_accuracy
        FROM point_pairs
        WHERE point_to_id IS NOT NULL
        ORDER BY timestamp ASC, point_from_id ASC
    """)
    
    rows = db.execute(query, {"tid": track_id}).mappings().all()
    
    segments = []
    for row in rows:
        distance = float(row["distance_m"])
        time_delta = float(row["time_delta_s"])
        
        # Calculate speed safely
        if time_delta > 0:
            speed = distance / time_delta
        else:
            speed = None
            
        issues = []
        
        # 1. IMPOSSIBLE_SPEED
        if speed is not None and speed > MAX_SPEED_MPS:
            issues.append("IMPOSSIBLE_SPEED")
            
        # 2. LARGE_TIME_GAP
        if time_delta > MAX_TIME_GAP_S:
            issues.append("LARGE_TIME_GAP")
            
        # 3. LOW_ACCURACY
        acc_from = row.get("point_from_accuracy")
        acc_to = row.get("point_to_accuracy")
        if (acc_from is not None and acc_from > MAX_ACCURACY_M) or (acc_to is not None and acc_to > MAX_ACCURACY_M):
            issues.append("LOW_ACCURACY")
            
        segments.append(
            TrackSegmentResponse(
                point_from_id=row["point_from_id"],
                point_to_id=row["point_to_id"],
                distance_m=distance,
                time_delta_s=time_delta,
                calculated_speed_mps=speed,
                issues=issues
            )
        )
    return segments


def get_track_validation(db: Session, track_id: int, user: User | None = None, segments: list | None = None):
    from app.schemas.track import TrackValidationResponse
    
    # get_track_summary handles 404
    summary = get_track_summary(db=db, track_id=track_id, user=user)
    if segments is None:
        segments = get_track_segments(db=db, track_id=track_id, user=user)
    
    segments_count = len(segments)
    
    valid_speeds = [seg.calculated_speed_mps for seg in segments if seg.calculated_speed_mps is not None]
    max_speed_mps = max(valid_speeds) if valid_speeds else None
    
    segments_with_issues = 0
    impossible_speed_count = 0
    large_time_gap_count = 0
    low_accuracy_count = 0
    
    for seg in segments:
        if seg.issues:
            segments_with_issues += 1
            if "IMPOSSIBLE_SPEED" in seg.issues:
                impossible_speed_count += 1
            if "LARGE_TIME_GAP" in seg.issues:
                large_time_gap_count += 1
            if "LOW_ACCURACY" in seg.issues:
                low_accuracy_count += 1
                
    return TrackValidationResponse(
        track_id=track_id,
        points_count=summary.points_count,
        segments_count=segments_count,
        total_distance_m=summary.distance_m,
        duration_s=summary.duration_seconds,
        max_speed_mps=max_speed_mps,
        average_speed_mps=summary.average_speed_mps,
        segments_with_issues=segments_with_issues,
        impossible_speed_count=impossible_speed_count,
        large_time_gap_count=large_time_gap_count,
        low_accuracy_count=low_accuracy_count,
    )
