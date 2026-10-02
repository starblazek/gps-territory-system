from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from sqlalchemy import func
import json

from app.database import get_db
from app.dependencies import current_user_dependency
from app.models.user import User
from app.models.track import Track
from app.models.territory import VirtualTerritory

router = APIRouter(prefix="/geojson", tags=["geojson"])

@router.get("/tracks")
def get_tracks_geojson(
    db: Session = Depends(get_db),
    user: User = Depends(current_user_dependency),
):
    """Return all finished tracks as a GeoJSON FeatureCollection."""
    tracks = db.query(Track.id, func.ST_AsGeoJSON(Track.geometry).label("geojson")).filter(Track.user_id == user.id, Track.geometry.is_not(None)).all()
    
    features = []
    for t in tracks:
        if t.geojson:
            features.append({
                "type": "Feature",
                "geometry": json.loads(t.geojson),
                "properties": {
                    "id": t.id,
                    "type": "track"
                }
            })
            
    return {
        "type": "FeatureCollection",
        "features": features
    }

@router.get("/territories")
def get_territories_geojson(
    db: Session = Depends(get_db),
    user: User = Depends(current_user_dependency),
):
    """Return all territories as a GeoJSON FeatureCollection."""
    territories = db.query(VirtualTerritory.id, VirtualTerritory.track_id, VirtualTerritory.area_m2, VirtualTerritory.owner_id, func.ST_AsGeoJSON(VirtualTerritory.geometry).label("geojson")).all()
    
    features = []
    for t in territories:
        if t.geojson:
            features.append({
                "type": "Feature",
                "geometry": json.loads(t.geojson),
                "properties": {
                    "id": t.id,
                    "track_id": t.track_id,
                    "area_m2": t.area_m2,
                    "type": "territory",
                    "is_mine": (user is not None and t.owner_id == user.id)
                }
            })
            
    return {
        "type": "FeatureCollection",
        "features": features
    }
