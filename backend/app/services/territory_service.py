from datetime import datetime, timezone
from fastapi import HTTPException, status
from sqlalchemy.orm import Session
from sqlalchemy import func, text
from sqlalchemy.exc import IntegrityError
from geoalchemy2.elements import WKTElement

from app.models.track import Track
from app.models.track_point import TrackPoint
from app.models.territory import VirtualTerritory
from app.models.user import User
from app.schemas.territory import TerritoryResponse

CLOSURE_THRESHOLD_M: float = 50.0
MIN_POINTS_FOR_TERRITORY: int = 4


def create_territory_from_track(db: Session, track_id: int, user: User | None = None) -> TerritoryResponse:
    # 1. Check track exists — lock row to prevent concurrent territory creation race
    query = db.query(Track).filter(Track.id == track_id)
    if user is not None:
        query = query.filter(Track.user_id == user.id)
    track = query.with_for_update().first()
    if not track:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Track not found"
        )

    # 2. Check track is finished
    if not track.finished_at:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Track is not finished",
        )

    # 3. Check if territory already exists
    existing = db.query(VirtualTerritory).filter(VirtualTerritory.track_id == track_id).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Territory already exists for this track",
        )

    # 4. Check minimum points
    points_count = (
        db.query(func.count(TrackPoint.id))
        .filter(TrackPoint.track_id == track_id)
        .scalar()
    ) or 0
    if points_count < MIN_POINTS_FOR_TERRITORY:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Track has too few points: {points_count} < {MIN_POINTS_FOR_TERRITORY}",
        )

    # 5. Check closure distance using geography to get meters
    distance = db.execute(
        text(
            """
            SELECT ST_Distance(
                ST_StartPoint(geometry)::geography,
                ST_EndPoint(geometry)::geography
            )
            FROM tracks
            WHERE id = :tid
            """
        ),
        {"tid": track_id},
    ).scalar()

    if distance is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Track geometry is invalid or missing",
        )

    if distance > CLOSURE_THRESHOLD_M:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Track is not closed. Distance between start and end is {distance:.2f}m (threshold {CLOSURE_THRESHOLD_M}m)",
        )

    # 6. Build Polygon, make valid if needed, and check type/area
    polygon_result = db.execute(
        text(
            """
            WITH closed_line AS (
                SELECT ST_AddPoint(geometry, ST_StartPoint(geometry)) AS geom
                FROM tracks
                WHERE id = :tid
            ),
            raw_poly AS (
                SELECT ST_MakePolygon(geom) AS geom
                FROM closed_line
            ),
            valid_poly AS (
                SELECT ST_MakeValid(geom) AS geom
                FROM raw_poly
            )
            SELECT
                ST_GeometryType(geom) AS geom_type,
                ST_AsText(ST_Multi(geom)) AS wkt,
                ST_Area(geom::geography) AS area_m2
            FROM valid_poly
            """
        ),
        {"tid": track_id},
    ).mappings().first()

    if not polygon_result or not polygon_result["wkt"]:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Failed to process geometry",
        )

    if polygon_result["geom_type"] != "ST_Polygon":
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Resulting geometry is not a single POLYGON. Got {polygon_result['geom_type']}",
        )

    area_m2 = float(polygon_result["area_m2"])
    if area_m2 <= 0:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Polygon has zero or negative area",
        )

    # 7. Start capture transaction logic
    # Serialize concurrent captures to avoid phantom reads
    db.execute(text("SELECT pg_advisory_xact_lock(102)"))

    # 8. Save Territory initially
    territory = VirtualTerritory(
        track_id=track_id,
        owner_id=track.user_id,
        geometry=WKTElement(polygon_result["wkt"], srid=4326),
        area_m2=area_m2,
        created_at=datetime.now(timezone.utc),
    )
    db.add(territory)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Territory already exists for this track")

    try:
        # 9. Find overlapping territories and lock them
        MIN_TERRITORY_AREA_M2 = 50.0

        locked_ids = db.scalars(
            text("""
                SELECT id FROM virtual_territories 
                WHERE ST_Intersects(geometry, ST_GeomFromText(:wkt, 4326)) 
                AND id != :new_id 
                FOR UPDATE
            """),
            {"wkt": polygon_result["wkt"], "new_id": territory.id}
        ).all()

        if locked_ids:
            # 10. Update geometries and calculate new areas using CTE
            # Note: ST_Difference could return EMPTY, CollectionExtract preserves only polygonal
            update_query = text("""
                WITH diff AS (
                    SELECT 
                        id,
                        ST_Multi(
                            ST_CollectionExtract(
                                ST_MakeValid(
                                    ST_Difference(geometry, ST_GeomFromText(:wkt, 4326))
                                ), 3
                            )
                        ) AS new_geom
                    FROM virtual_territories
                    WHERE id = ANY(:locked_ids)
                )
                UPDATE virtual_territories vt
                SET 
                    geometry = diff.new_geom,
                    area_m2 = ST_Area(diff.new_geom::geography)
                FROM diff
                WHERE vt.id = diff.id
                RETURNING vt.id, vt.area_m2
            """)
            
            updated_rows = db.execute(
                update_query,
                {"wkt": polygon_result["wkt"], "locked_ids": list(locked_ids)}
            ).mappings().all()

            # 11. Delete those that are below the minimum area (including EMPTY geometries which have 0 area)
            to_delete = [row["id"] for row in updated_rows if float(row["area_m2"]) < MIN_TERRITORY_AREA_M2]
            if to_delete:
                db.execute(
                    text("DELETE FROM virtual_territories WHERE id = ANY(:del_ids)"),
                    {"del_ids": to_delete}
                )

        db.commit()
    except Exception as e:
        db.rollback()
        raise e
    db.refresh(territory)

    t_dict = {
        "id": territory.id,
        "track_id": territory.track_id,
        "area_m2": territory.area_m2,
        "created_at": territory.created_at,
        "is_mine": True
    }
    return TerritoryResponse(**t_dict)


def get_territories(
    db: Session,
    time_from: datetime | None = None,
    time_to: datetime | None = None,
    user: User | None = None,
) -> list[TerritoryResponse]:
    query = db.query(VirtualTerritory)

    if time_from:
        query = query.filter(VirtualTerritory.created_at >= time_from)
    if time_to:
        query = query.filter(VirtualTerritory.created_at <= time_to)

    query = query.order_by(VirtualTerritory.created_at.asc())

    territories = query.all()
    result = []
    for t in territories:
        t_dict = {
            "id": t.id,
            "track_id": t.track_id,
            "area_m2": t.area_m2,
            "created_at": t.created_at,
            "is_mine": (user is not None and t.owner_id == user.id)
        }
        result.append(TerritoryResponse(**t_dict))
    return result
