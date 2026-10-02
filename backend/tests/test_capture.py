import pytest
from app.database import SessionLocal
from app.models.territory import VirtualTerritory
from app.models.user import User
from app.models.track import Track
from fastapi.testclient import TestClient
from app.main import app
from datetime import datetime, timezone
from geoalchemy2.elements import WKTElement
import sqlalchemy as sa

client = TestClient(app, headers={"X-User": "test_capture_user"})
client2 = TestClient(app, headers={"X-User": "foreign_capture_user"})

def _make_custom_track(c, coords, user_header=None):
    if user_header:
        c = TestClient(app, headers={"X-User": user_header})
    resp = c.post("/tracks", json={"sport_type": "running"})
    track_id = resp.json()["id"]
    for i, (lat, lon) in enumerate(coords):
        c.post(f"/tracks/{track_id}/points", json={
            "latitude": lat, "longitude": lon, 
            "timestamp": f"2026-01-01T10:0{i}:00Z" if i < 10 else f"2026-01-01T10:{i}:00Z"
        })
    c.post(f"/tracks/{track_id}/finish")
    return track_id

def _create_territory(c, coords, user_header=None):
    coords.append(coords[0])
    track_id = _make_custom_track(c, coords, user_header)
    if user_header:
        c = TestClient(app, headers={"X-User": user_header})
    resp = c.post(f"/tracks/{track_id}/territory")
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]

def _get_territory_from_db(tid):
    with SessionLocal() as db:
        res = db.execute(sa.text("""
            SELECT ST_AsText(geometry) as wkt, ST_GeometryType(geometry) as type, ST_NumGeometries(geometry) as num, area_m2 
            FROM virtual_territories WHERE id = :tid
        """), {"tid": tid}).mappings().first()
        return res

def test_capture_no_overlap():
    t1 = _create_territory(client, [(50.0, 50.0), (50.0, 50.1), (50.1, 50.1), (50.1, 50.0)])
    area1_before = _get_territory_from_db(t1)["area_m2"]
    
    t2 = _create_territory(client, [(51.0, 51.0), (51.0, 51.1), (51.1, 51.1), (51.1, 51.0)])
    
    area1_after = _get_territory_from_db(t1)["area_m2"]
    assert area1_before == area1_after

def test_capture_partial_overlap():
    t1 = _create_territory(client, [(50.0, 50.0), (50.0, 50.2), (50.2, 50.2), (50.2, 50.0)])
    area1_before = _get_territory_from_db(t1)["area_m2"]
    
    coords2 = [(50.1, 50.1), (50.1, 50.3), (50.3, 50.3), (50.3, 50.1)]
    t2 = _create_territory(client, list(coords2))
    
    t1_db = _get_territory_from_db(t1)
    t2_db = _get_territory_from_db(t2)
    
    assert t1_db["area_m2"] < area1_before
    
    wkt2 = "POLYGON((" + ",".join([f"{lon} {lat}" for lat, lon in coords2 + [coords2[0]]]) + "))"
    with SessionLocal() as db:
        import sqlalchemy as sa
        expected_area2 = db.execute(sa.text("SELECT ST_Area(ST_GeomFromText(:wkt, 4326)::geography)"), {"wkt": wkt2}).scalar()
        
    assert t2_db is not None
    assert abs(t2_db["area_m2"] - expected_area2) < 0.1

def test_capture_split_multipolygon():
    t1 = _create_territory(client, [(50.0, 50.0), (50.0, 50.4), (50.2, 50.4), (50.2, 50.0)])
    t2 = _create_territory(client, [(50.1, 49.9), (50.1, 50.5), (50.15, 50.5), (50.15, 49.9)])
    
    t1_db = _get_territory_from_db(t1)
    assert t1_db["type"] == "ST_MultiPolygon"
    assert t1_db["num"] == 2

def test_capture_full_overlap_delete():
    t1 = _create_territory(client, [(50.05, 50.05), (50.05, 50.1), (50.1, 50.1), (50.1, 50.05)])
    t2 = _create_territory(client, [(50.0, 50.0), (50.0, 50.2), (50.2, 50.2), (50.2, 50.0)])
    
    t1_db = _get_territory_from_db(t1)
    assert t1_db is None

def test_capture_boundary_touch():
    t1 = _create_territory(client, [(50.0, 50.0), (50.0, 50.1), (50.1, 50.1), (50.1, 50.0)])
    area1_before = _get_territory_from_db(t1)["area_m2"]
    t2 = _create_territory(client, [(50.1, 50.0), (50.1, 50.1), (50.2, 50.1), (50.2, 50.0)])
    
    area1_after = _get_territory_from_db(t1)["area_m2"]
    assert abs(area1_before - area1_after) < 0.1

def test_capture_point_touch():
    t1 = _create_territory(client, [(50.0, 50.0), (50.0, 50.1), (50.1, 50.1), (50.1, 50.0)])
    area1_before = _get_territory_from_db(t1)["area_m2"]
    t2 = _create_territory(client, [(50.1, 50.1), (50.1, 50.2), (50.2, 50.2), (50.2, 50.1)])
    
    area1_after = _get_territory_from_db(t1)["area_m2"]
    assert abs(area1_before - area1_after) < 0.1

def test_capture_multiple_territories():
    t1 = _create_territory(client, [(50.0, 50.0), (50.0, 50.2), (50.2, 50.2), (50.2, 50.0)])
    t2 = _create_territory(client, [(50.4, 50.0), (50.4, 50.2), (50.6, 50.2), (50.6, 50.0)])
    area1_before = _get_territory_from_db(t1)["area_m2"]
    area2_before = _get_territory_from_db(t2)["area_m2"]
    
    t3 = _create_territory(client, [(50.1, 50.1), (50.1, 50.5), (50.5, 50.5), (50.5, 50.1)])
    
    t1_db = _get_territory_from_db(t1)
    t2_db = _get_territory_from_db(t2)
    assert t1_db["area_m2"] < area1_before
    assert t2_db["area_m2"] < area2_before

def test_capture_self_capture():
    t1 = _create_territory(client, [(50.0, 50.0), (50.0, 50.2), (50.2, 50.2), (50.2, 50.0)])
    area1_before = _get_territory_from_db(t1)["area_m2"]
    t2 = _create_territory(client, [(50.1, 50.1), (50.1, 50.3), (50.3, 50.3), (50.3, 50.1)])
    assert _get_territory_from_db(t1)["area_m2"] < area1_before

def test_capture_foreign_capture():
    t1 = _create_territory(client, [(50.0, 50.0), (50.0, 50.2), (50.2, 50.2), (50.2, 50.0)])
    area1_before = _get_territory_from_db(t1)["area_m2"]
    t2 = _create_territory(client, [(50.1, 50.1), (50.1, 50.3), (50.3, 50.3), (50.3, 50.1)], user_header="foreign_capture_user")
    assert _get_territory_from_db(t1)["area_m2"] < area1_before

def test_capture_minimum_area():
    t1 = _create_territory(client, [(50.000, 50.000), (50.000, 50.010), (50.010, 50.010), (50.010, 50.000)])
    # Bite off almost everything, leaving less than 50m2
    # Latitude 1 deg ~ 111km, 0.0001 ~ 11m
    # Let's just create a territory that covers exactly the first one EXCEPT a tiny sliver.
    t2 = _create_territory(client, [(50.0000005, 50.000), (50.0000005, 50.010), (50.010, 50.010), (50.010, 50.000), (50.0000005, 50.000)])
    
    t1_db = _get_territory_from_db(t1)
    assert t1_db is None

def test_capture_rollback(monkeypatch):
    t1 = _create_territory(client, [(50.0, 50.0), (50.0, 50.2), (50.2, 50.2), (50.2, 50.0)])
    area1_before = _get_territory_from_db(t1)["area_m2"]
    
    track_id = _make_custom_track(client, [(50.1, 50.1), (50.1, 50.3), (50.3, 50.3), (50.3, 50.1), (50.1, 50.1)])
    
    def fake_execute(*args, **kwargs):
        raise Exception("Mock DB Failure during update")

    from app.services import territory_service
    original_scalars = territory_service.db_execute if hasattr(territory_service, 'db_execute') else None
    
    # We will monkeypatch Session.execute
    import sqlalchemy.orm.session
    original_execute = sqlalchemy.orm.session.Session.execute
    def new_execute(self, statement, params=None, *args, **kwargs):
        if "UPDATE virtual_territories" in str(statement):
            raise Exception("Mock DB Failure during update")
        return original_execute(self, statement, params, *args, **kwargs)
    
    monkeypatch.setattr(sqlalchemy.orm.session.Session, "execute", new_execute)
    
    import pytest
    with pytest.raises(Exception):
        client.post(f"/tracks/{track_id}/territory")
    
    # Assert A is unchanged
    t1_db = _get_territory_from_db(t1)
    assert t1_db["area_m2"] == area1_before
    
    # Assert B is not in DB
    with SessionLocal() as db:
        res = db.execute(sa.text("SELECT id FROM virtual_territories WHERE track_id = :tid"), {"tid": track_id}).scalar()
        assert res is None
