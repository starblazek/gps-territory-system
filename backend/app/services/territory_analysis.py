from fastapi import HTTPException, status
from sqlalchemy.orm import Session
from sqlalchemy import text

from app.schemas.territory import TerritoryIntersectionResponse
from app.models.territory import VirtualTerritory
from app.models.track import Track
from app.models.user import User


def analyze_territory_intersection(db: Session, id_a: int, id_b: int, user: User | None = None) -> TerritoryIntersectionResponse:
    if id_a == id_b:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot analyze intersection of a territory with itself",
        )

    if user is not None:
        owned_ids = {
            row[0]
            for row in db.query(VirtualTerritory.id)
            .join(Track, VirtualTerritory.track_id == Track.id)
            .filter(VirtualTerritory.id.in_([id_a, id_b]), Track.user_id == user.id)
            .all()
        }
        if owned_ids != {id_a, id_b}:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="One or both territories not found")

    # Use CASE WHEN ST_Intersects(...) to avoid costly ST_Intersection on geometries that don't overlap.
    # Casting to geography gets us precise area in square meters.
    query = text("""
        SELECT
            a.id AS a_id,
            b.id AS b_id,
            a.area_m2 AS a_area,
            b.area_m2 AS b_area,
            ST_Intersects(a.geometry, b.geometry) AS intersects,
            CASE
                WHEN ST_Intersects(a.geometry, b.geometry) THEN
                    ST_Area(ST_Intersection(a.geometry, b.geometry)::geography)
                ELSE 0.0
            END AS intersection_area_m2
        FROM virtual_territories a, virtual_territories b
        WHERE a.id = :id_a AND b.id = :id_b
    """)

    result = db.execute(query, {"id_a": id_a, "id_b": id_b}).mappings().first()

    if not result:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="One or both territories not found",
        )

    intersects = bool(result["intersects"])
    intersection_area = float(result["intersection_area_m2"])
    a_area = float(result["a_area"])
    b_area = float(result["b_area"])

    # Avoid division by zero just in case area is somehow 0
    percent_a = round((intersection_area / a_area * 100.0) if a_area > 0 else 0.0, 2)
    percent_b = round((intersection_area / b_area * 100.0) if b_area > 0 else 0.0, 2)

    return TerritoryIntersectionResponse(
        territory_a_id=id_a,
        territory_b_id=id_b,
        intersects=intersects,
        intersection_area_m2=round(intersection_area, 2),
        percent_of_a=percent_a,
        percent_of_b=percent_b,
    )
