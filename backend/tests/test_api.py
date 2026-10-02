"""
Stage 1 + Stage 2 API tests.

All tests run against the real PostgreSQL + PostGIS instance running in Docker.
No mocks, no SQLite.

IMPORTANT: Tests MUST run against the test database (territory_test), not the
production database. Set TEST_DATABASE_URL before running pytest:
    $env:TEST_DATABASE_URL = "postgresql+psycopg://postgres:postgres@localhost:5432/territory_test"
    pytest tests/
"""
import struct
import pytest
from datetime import datetime, timezone, timedelta
from fastapi.testclient import TestClient
from app.main import app
from app.database import SessionLocal
from app.models import TrackPoint
from sqlalchemy import text

client = TestClient(app, headers={"X-User": "test-suite"})

# ──────────────────────────────────────────────────────────────
# Helpers
# ──────────────────────────────────────────────────────────────

def _make_synthetic_track(sport_type: str = "running", n_points: int = 15) -> tuple[int, list[dict]]:
    """Create a track and add n_points synthetic GPS points. Returns (track_id, points)."""
    track_resp = client.post("/tracks", json={"sport_type": sport_type})
    assert track_resp.status_code == 201
    track_id = track_resp.json()["id"]

    base_lat = 51.7681
    base_lon = 55.0972
    base_time = datetime(2026, 9, 25, 8, 0, 0, tzinfo=timezone.utc)

    points = []
    for i in range(n_points):
        payload = {
            "latitude": round(base_lat + i * 0.0002, 6),
            "longitude": round(base_lon + i * 0.0003, 6),
            "timestamp": (base_time + timedelta(seconds=i * 30)).isoformat(),
            "accuracy": round(5.0 + (i % 3) * 0.5, 1),
            "speed": round(3.0 + (i % 4) * 0.2, 1),
        }
        res = client.post(f"/tracks/{track_id}/points", json=payload)
        assert res.status_code == 201
        points.append(payload)

    return track_id, points


# ──────────────────────────────────────────────────────────────
# Stage 1 tests (preserved)
# ──────────────────────────────────────────────────────────────

def test_health_check():
    """GET /health returns status ok."""
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_openapi_docs_available():
    """OpenAPI schema includes all expected paths."""
    response = client.get("/openapi.json")
    assert response.status_code == 200
    data = response.json()
    paths = data["paths"]
    assert "/health" in paths
    assert "/tracks" in paths
    assert "/tracks/{track_id}/points" in paths
    assert "/tracks/{track_id}/finish" in paths
    assert "/tracks/{track_id}/summary" in paths


def test_create_track():
    """POST /tracks creates a track with status active."""
    response = client.post("/tracks", json={"sport_type": "running"})
    assert response.status_code == 201
    data = response.json()
    assert "id" in data
    assert data["sport_type"] == "running"
    assert data["status"] == "active"
    assert "started_at" in data
    assert "user_id" in data


def test_add_gps_point():
    """POST /tracks/{id}/points stores POINT(longitude latitude) with SRID 4326."""
    track_resp = client.post("/tracks", json={"sport_type": "cycling"})
    assert track_resp.status_code == 201
    track_id = track_resp.json()["id"]

    point_payload = {
        "latitude": 51.7681,
        "longitude": 55.0972,
        "timestamp": "2026-09-25T01:20:00Z",
        "accuracy": 7.5,
        "speed": 2.8,
    }
    point_resp = client.post(f"/tracks/{track_id}/points", json=point_payload)
    assert point_resp.status_code == 201
    point_data = point_resp.json()

    assert point_data["track_id"] == track_id
    assert pytest.approx(point_data["latitude"], rel=1e-5) == 51.7681
    assert pytest.approx(point_data["longitude"], rel=1e-5) == 55.0972
    assert point_data["accuracy"] == 7.5
    assert point_data["speed"] == 2.8


def test_add_point_to_nonexistent_track():
    """POST /tracks/999999/points returns 404."""
    response = client.post(
        "/tracks/999999/points",
        json={"latitude": 51.7681, "longitude": 55.0972, "timestamp": "2026-09-25T01:20:00Z"},
    )
    assert response.status_code == 404
    assert "not found" in response.json()["detail"].lower()


def test_invalid_coordinates_validation():
    """Pydantic rejects latitude > 90."""
    track_resp = client.post("/tracks", json={"sport_type": "running"})
    track_id = track_resp.json()["id"]
    response = client.post(
        f"/tracks/{track_id}/points",
        json={"latitude": 95.0, "longitude": 55.0, "timestamp": "2026-09-25T01:20:00Z"},
    )
    assert response.status_code == 422


def test_synthetic_track_with_multiple_points():
    """15 GPS points created and coordinates round-trip correctly."""
    track_id, points = _make_synthetic_track(n_points=15)
    assert len(points) == 15
    assert points[0]["latitude"] == 51.7681
    assert points[0]["longitude"] == 55.0972


# ──────────────────────────────────────────────────────────────
# Stage 2 tests
# ──────────────────────────────────────────────────────────────

def test_finish_track_sets_finished_at():
    """POST /tracks/{id}/finish sets finished_at and returns status finished."""
    track_id, _ = _make_synthetic_track(n_points=5)

    finish_resp = client.post(f"/tracks/{track_id}/finish")
    assert finish_resp.status_code == 200
    data = finish_resp.json()
    assert data["status"] == "finished"
    assert data["finished_at"] is not None


def test_finish_track_twice_returns_conflict():
    """POST /tracks/{id}/finish twice returns 409."""
    track_id, _ = _make_synthetic_track(n_points=5)
    client.post(f"/tracks/{track_id}/finish")
    resp = client.post(f"/tracks/{track_id}/finish")
    assert resp.status_code == 409


def test_finished_track_rejects_late_point():
    track_id, _ = _make_synthetic_track(n_points=2)
    assert client.post(f"/tracks/{track_id}/finish").status_code == 200
    response = client.post(f"/tracks/{track_id}/points", json={
        "latitude": 51.9,
        "longitude": 55.9,
        "timestamp": "2026-09-25T02:00:00Z",
    })
    assert response.status_code == 409


def test_track_ownership_isolation():
    user_a = TestClient(app, headers={"X-User": "user-a-ownership"})
    user_b = TestClient(app, headers={"X-User": "user-b-ownership"})
    created = user_a.post("/tracks", json={"sport_type": "running"})
    assert created.status_code == 201
    track_id = created.json()["id"]

    assert user_b.get(f"/tracks/{track_id}/summary").status_code == 404
    assert user_b.post(f"/tracks/{track_id}/finish").status_code == 404
    assert user_b.post(f"/tracks/{track_id}/points", json={
        "latitude": 51.0,
        "longitude": 55.0,
        "timestamp": "2026-09-25T02:00:00Z",
    }).status_code == 404


def test_naive_timestamp_is_rejected():
    track_id = client.post("/tracks", json={"sport_type": "running"}).json()["id"]
    response = client.post(f"/tracks/{track_id}/points", json={
        "latitude": 51.0,
        "longitude": 55.0,
        "timestamp": "2026-09-25T02:00:00",
    })
    assert response.status_code == 422


def test_finish_nonexistent_track_returns_404():
    """POST /tracks/999999/finish returns 404."""
    resp = client.post("/tracks/999999/finish")
    assert resp.status_code == 404


def test_linestring_stored_in_postgis():
    """After finishing, tracks.geometry contains a valid LINESTRING with SRID 4326."""
    track_id, _ = _make_synthetic_track(n_points=10)
    client.post(f"/tracks/{track_id}/finish")

    with SessionLocal() as db:
        row = db.execute(text("""
            SELECT
                ST_GeometryType(geometry) AS geom_type,
                ST_SRID(geometry)         AS srid,
                ST_AsText(geometry)       AS wkt,
                ST_NPoints(geometry)      AS npoints
            FROM tracks
            WHERE id = :tid
        """), {"tid": track_id}).mappings().first()

    assert row is not None
    assert row["geom_type"] == "ST_LineString"
    assert row["srid"] == 4326
    assert row["wkt"].startswith("LINESTRING(")
    assert row["npoints"] == 10


def test_linestring_coordinate_order():
    """
    LineString is built as LINESTRING(longitude latitude ...).
    For the first point: lat=51.7681, lon=55.0972.
    ST_X(StartPoint) should be 55.0972 (longitude) and ST_Y should be 51.7681 (latitude).
    """
    track_id, _ = _make_synthetic_track(n_points=5)
    client.post(f"/tracks/{track_id}/finish")

    with SessionLocal() as db:
        row = db.execute(text("""
            SELECT
                ST_X(ST_StartPoint(geometry)) AS start_x,
                ST_Y(ST_StartPoint(geometry)) AS start_y
            FROM tracks
            WHERE id = :tid
        """), {"tid": track_id}).mappings().first()

    # X = longitude, Y = latitude
    assert pytest.approx(row["start_x"], rel=1e-5) == 55.0972
    assert pytest.approx(row["start_y"], rel=1e-5) == 51.7681


def test_linestring_srid_4326():
    """ST_SRID of stored geometry must be 4326."""
    track_id, _ = _make_synthetic_track(n_points=5)
    client.post(f"/tracks/{track_id}/finish")

    with SessionLocal() as db:
        srid = db.execute(
            text("SELECT ST_SRID(geometry) FROM tracks WHERE id = :tid"),
            {"tid": track_id},
        ).scalar()

    assert srid == 4326


def test_distance_in_metres_via_geography():
    """
    ST_Length(geometry::geography) returns metres (geodesic distance).
    15 points with steps of 0.0002 lat / 0.0003 lon ≈ tens of metres each step.
    Result must be > 0 and realistic (not in degrees ≈ 0.003).
    """
    track_id, _ = _make_synthetic_track(n_points=15)
    client.post(f"/tracks/{track_id}/finish")

    with SessionLocal() as db:
        dist_m = db.execute(
            text("SELECT ST_Length(geometry::geography) FROM tracks WHERE id = :tid"),
            {"tid": track_id},
        ).scalar()

    assert dist_m is not None
    assert dist_m > 1.0  # definitely more than 1 metre
    assert dist_m < 100_000.0  # less than 100 km for a synthetic 15-point track


def test_summary_for_finished_track():
    """GET /tracks/{id}/summary returns correct shape and positive values after finish."""
    track_id, _ = _make_synthetic_track(n_points=15)
    client.post(f"/tracks/{track_id}/finish")

    resp = client.get(f"/tracks/{track_id}/summary")
    assert resp.status_code == 200
    data = resp.json()

    assert data["track_id"] == track_id
    assert data["points_count"] == 15
    assert data["distance_m"] is not None and data["distance_m"] > 0
    # duration_seconds may be 0 in fast test environments (start/finish nearly simultaneous)
    assert data["duration_seconds"] is not None and data["duration_seconds"] >= 0
    # If duration > 0, speed must be computed; if duration == 0, speed stays None (no division by zero)
    if data["duration_seconds"] > 0:
        assert data["average_speed_mps"] is not None and data["average_speed_mps"] > 0
        assert data["average_speed_kmh"] is not None and data["average_speed_kmh"] > 0
        assert pytest.approx(data["average_speed_kmh"], rel=1e-2) == data["average_speed_mps"] * 3.6
    else:
        # duration_seconds == 0 → speed is intentionally None to prevent division by zero
        assert data["average_speed_mps"] is None
        assert data["average_speed_kmh"] is None


def test_summary_for_nonexistent_track():
    """GET /tracks/999999/summary returns 404."""
    resp = client.get("/tracks/999999/summary")
    assert resp.status_code == 404


def test_summary_for_track_without_points():
    """GET /tracks/{id}/summary for a track with no points returns points_count=0 and nulls."""
    track_resp = client.post("/tracks", json={"sport_type": "running"})
    track_id = track_resp.json()["id"]
    # Finish without adding any points
    client.post(f"/tracks/{track_id}/finish")

    resp = client.get(f"/tracks/{track_id}/summary")
    assert resp.status_code == 200
    data = resp.json()
    assert data["points_count"] == 0
    assert data["distance_m"] is None
    assert data["average_speed_mps"] is None
    assert data["average_speed_kmh"] is None


def test_summary_no_division_by_zero_instant_track():
    """
    A track finished immediately after creation has duration ≈ 0.
    When duration_seconds <= 0, average speed must be None (no division by zero).
    This is simulated by finishing a 1-point track (1 point → no LineString → distance_m=None).
    """
    track_resp = client.post("/tracks", json={"sport_type": "running"})
    track_id = track_resp.json()["id"]
    # Add only 1 point — insufficient for LineString (requires ≥ 2)
    client.post(f"/tracks/{track_id}/points", json={
        "latitude": 51.7681,
        "longitude": 55.0972,
        "timestamp": "2026-09-25T08:00:00Z",
    })
    client.post(f"/tracks/{track_id}/finish")

    resp = client.get(f"/tracks/{track_id}/summary")
    assert resp.status_code == 200
    data = resp.json()
    # distance_m must be None (only 1 point → no LineString built)
    assert data["distance_m"] is None
    # Speed cannot be computed without distance
    assert data["average_speed_mps"] is None
    assert data["average_speed_kmh"] is None


def test_trackpoint_ewkb_coordinate_order_via_struct():
    """
    Verify EWKB raw bytes from PostGIS store (longitude, latitude) as (X, Y).
    Uses struct to decode WKB without Shapely.
    """
    track_resp = client.post("/tracks", json={"sport_type": "running"})
    track_id = track_resp.json()["id"]
    client.post(f"/tracks/{track_id}/points", json={
        "latitude": 51.7681,
        "longitude": 55.0972,
        "timestamp": "2026-09-25T08:00:00Z",
    })

    with SessionLocal() as db:
        pt = db.query(TrackPoint).filter(TrackPoint.track_id == track_id).first()
        raw = bytes(pt.location.data)

    # EWKB little-endian: byte_order(1) type(4) srid(4) x(8) y(8)
    lon, lat = struct.unpack_from("<dd", raw, 9)
    assert pytest.approx(lon, rel=1e-5) == 55.0972  # X = longitude
    assert pytest.approx(lat, rel=1e-5) == 51.7681  # Y = latitude

# ──────────────────────────────────────────────────────────────
# Stage 3 tests
# ──────────────────────────────────────────────────────────────

def _make_custom_track(coords: list[tuple[float, float]]) -> int:
    track_resp = client.post("/tracks", json={"sport_type": "running"})
    track_id = track_resp.json()["id"]
    base_time = datetime(2026, 9, 25, 8, 0, 0, tzinfo=timezone.utc)
    for i, (lat, lon) in enumerate(coords):
        client.post(f"/tracks/{track_id}/points", json={
            "latitude": lat,
            "longitude": lon,
            "timestamp": (base_time + timedelta(seconds=i * 10)).isoformat(),
        })
    return track_id


def test_territory_success():
    """Create a territory from a closed square track."""
    # ~111 meters per 0.001 degree of latitude
    coords = [
        (51.000, 55.000),
        (51.001, 55.000),
        (51.001, 55.001),
        (51.000, 55.001),
        (51.000, 55.000) # Close the loop exactly
    ]
    track_id = _make_custom_track(coords)
    client.post(f"/tracks/{track_id}/finish")

    resp = client.post(f"/tracks/{track_id}/territory")
    assert resp.status_code == 201
    data = resp.json()
    assert data["track_id"] == track_id
    assert "is_mine" in data
    assert data["is_mine"] is True
    assert data["area_m2"] > 0
    assert "id" in data


def test_territory_unclosed_track():
    """Distance between start and end is > CLOSURE_THRESHOLD_M."""
    coords = [
        (51.000, 55.000),
        (51.001, 55.000),
        (51.002, 55.000),
        (51.003, 55.000), # Not returning
    ]
    track_id = _make_custom_track(coords)
    client.post(f"/tracks/{track_id}/finish")

    resp = client.post(f"/tracks/{track_id}/territory")
    assert resp.status_code == 422
    assert "not closed" in resp.json()["detail"].lower()


def test_territory_insufficient_points():
    """Track has < 4 points."""
    coords = [
        (51.000, 55.000),
        (51.001, 55.000),
        (51.000, 55.000), # 3 points, closed, but not enough for territory
    ]
    track_id = _make_custom_track(coords)
    client.post(f"/tracks/{track_id}/finish")

    resp = client.post(f"/tracks/{track_id}/territory")
    assert resp.status_code == 422
    assert "too few points" in resp.json()["detail"].lower()


def test_territory_unfinished_track():
    """Track is not finished."""
    coords = [(51.0, 55.0)] * 4
    track_id = _make_custom_track(coords)
    # Did not call finish

    resp = client.post(f"/tracks/{track_id}/territory")
    assert resp.status_code == 422
    assert "not finished" in resp.json()["detail"].lower()


def test_territory_duplicate():
    """Cannot create two territories from one track."""
    coords = [(51.000, 55.000), (51.001, 55.000), (51.001, 55.001), (51.000, 55.001), (51.000, 55.000)]
    track_id = _make_custom_track(coords)
    client.post(f"/tracks/{track_id}/finish")

    resp1 = client.post(f"/tracks/{track_id}/territory")
    assert resp1.status_code == 201

    resp2 = client.post(f"/tracks/{track_id}/territory")
    assert resp2.status_code == 409
    assert "already exists" in resp2.json()["detail"].lower()


def test_territory_nonexistent_track():
    resp = client.post("/tracks/999999/territory")
    assert resp.status_code == 404


def test_territory_invalid_geometry_multipolygon():
    """
    A figure-8 track creates a self-intersecting polygon.
    ST_MakeValid resolves it to a MULTIPOLYGON.
    Our system should reject it with 422.
    """
    coords = [
        (51.000, 55.000),
        (51.002, 55.002),
        (51.000, 55.002),
        (51.002, 55.000),
        (51.000, 55.000), # closes, but intersects in the middle
    ]
    track_id = _make_custom_track(coords)
    client.post(f"/tracks/{track_id}/finish")

    resp = client.post(f"/tracks/{track_id}/territory")
    assert resp.status_code == 422
    assert "not a single polygon" in resp.json()["detail"].lower()


def test_batch_points_success():
    track_id = client.post("/tracks", json={"sport_type": "running"}).json()["id"]
    payload = {
        "points": [
            {
                "latitude": 51.7681,
                "longitude": 55.0972,
                "timestamp": "2026-09-25T01:20:00+00:00",
                "accuracy": 7.5,
                "speed": 2.8
            },
            {
                "latitude": 51.7682,
                "longitude": 55.0974,
                "timestamp": "2026-09-25T01:20:02+00:00",
                "accuracy": 8.0,
                "speed": 3.1
            }
        ]
    }
    resp = client.post(f"/tracks/{track_id}/points/batch", json=payload)
    assert resp.status_code == 201
    data = resp.json()
    assert data["added_count"] == 2
    assert len(data["point_ids"]) == 2


def test_batch_points_empty_rejected():
    track_id = client.post("/tracks", json={"sport_type": "running"}).json()["id"]
    payload = {"points": []}
    resp = client.post(f"/tracks/{track_id}/points/batch", json=payload)
    assert resp.status_code == 422


def test_batch_points_invalid_rejected():
    track_id = client.post("/tracks", json={"sport_type": "running"}).json()["id"]
    payload = {
        "points": [
            {
                "latitude": 51.7681,
                "longitude": 55.0972,
                "timestamp": "2026-09-25T01:20:00+00:00"
            },
            {
                "latitude": 99.0, # invalid
                "longitude": 55.0974,
                "timestamp": "2026-09-25T01:20:02+00:00"
            }
        ]
    }
    resp = client.post(f"/tracks/{track_id}/points/batch", json=payload)
    assert resp.status_code == 422
    
    # check atomicity: the first valid point should not be added
    summary = client.get(f"/tracks/{track_id}/summary")
    assert summary.json()["points_count"] == 0


def test_batch_points_finished_track_rejected():
    track_id = client.post("/tracks", json={"sport_type": "running"}).json()["id"]
    client.post(f"/tracks/{track_id}/finish")
    
    payload = {
        "points": [
            {
                "latitude": 51.7681,
                "longitude": 55.0972,
                "timestamp": "2026-09-25T01:20:00+00:00"
            }
        ]
    }
    resp = client.post(f"/tracks/{track_id}/points/batch", json=payload)
    assert resp.status_code == 409


def test_batch_points_ownership_isolation():
    user_a = TestClient(app, headers={"X-User": "user-a-batch"})
    user_b = TestClient(app, headers={"X-User": "user-b-batch"})
    
    track_id = user_a.post("/tracks", json={"sport_type": "running"}).json()["id"]
    
    payload = {
        "points": [
            {
                "latitude": 51.7681,
                "longitude": 55.0972,
                "timestamp": "2026-09-25T01:20:00+00:00"
            }
        ]
    }
    resp = user_b.post(f"/tracks/{track_id}/points/batch", json=payload)
    assert resp.status_code == 404

def test_batch_points_idempotency_with_uuid():
    track_id = client.post("/tracks", json={"sport_type": "running"}).json()["id"]
    
    payload = {
        "points": [
            {
                "client_point_id": "uuid-1",
                "latitude": 51.7681,
                "longitude": 55.0972,
                "timestamp": "2026-09-25T01:20:00+00:00"
            },
            {
                "client_point_id": "uuid-2",
                "latitude": 51.7682,
                "longitude": 55.0973,
                "timestamp": "2026-09-25T01:20:05+00:00"
            }
        ]
    }
    
    # First batch
    resp1 = client.post(f"/tracks/{track_id}/points/batch", json=payload)
    assert resp1.status_code == 201
    assert resp1.json()["added_count"] == 2
    
    # Second identical batch (retry)
    resp2 = client.post(f"/tracks/{track_id}/points/batch", json=payload)
    assert resp2.status_code == 201
    assert resp2.json()["added_count"] == 0
    assert len(resp2.json()["point_ids"]) == 2
    
    # Third batch with 1 existing and 1 new point
    payload3 = {
        "points": [
            {
                "client_point_id": "uuid-2",
                "latitude": 51.7682,
                "longitude": 55.0973,
                "timestamp": "2026-09-25T01:20:05+00:00"
            },
            {
                "client_point_id": "uuid-3",
                "latitude": 51.7683,
                "longitude": 55.0974,
                "timestamp": "2026-09-25T01:20:10+00:00"
            }
        ]
    }
    resp3 = client.post(f"/tracks/{track_id}/points/batch", json=payload3)
    assert resp3.status_code == 201
    assert resp3.json()["added_count"] == 1
    assert len(resp3.json()["point_ids"]) == 2
    
    # Verify total points count
    summary = client.get(f"/tracks/{track_id}/summary")
    assert summary.json()["points_count"] == 3


def test_territory_owner_independence():
    from app.database import SessionLocal
    from app.models.user import User
    from app.models.track import Track
    from app.models.territory import VirtualTerritory
    from geoalchemy2.elements import WKTElement
    from datetime import datetime, timezone
    import uuid

    db = SessionLocal()
    try:
        u_str = str(uuid.uuid4())[:8]
        user_a = User(username=f"user_a_{u_str}")
        user_b = User(username=f"user_b_{u_str}")
        db.add(user_a)
        db.add(user_b)
        db.commit()

        track = Track(user_id=user_a.id, sport_type="running", geometry=WKTElement("LINESTRING(0 0, 1 1)", srid=4326))
        db.add(track)
        db.commit()

        territory = VirtualTerritory(
            track_id=track.id,
            owner_id=user_b.id,
            area_m2=100.0,
            geometry=WKTElement("POLYGON((0 0, 1 0, 1 1, 0 1, 0 0))", srid=4326),
            created_at=datetime.now(timezone.utc)
        )
        db.add(territory)
        db.commit()

        saved = db.query(VirtualTerritory).filter(VirtualTerritory.id == territory.id).first()
        assert saved.track_id == track.id
        assert saved.owner_id == user_b.id
        assert saved.owner_id != saved.track.user_id
    finally:
        db.close()


def test_global_territory_visibility():
    from app.database import SessionLocal
    from app.models.user import User
    from app.models.track import Track
    from app.models.territory import VirtualTerritory
    from geoalchemy2.elements import WKTElement
    from datetime import datetime, timezone
    import uuid

    db = SessionLocal()
    try:
        u_str = str(uuid.uuid4())[:8]
        user_a = User(username=f"user_a_{u_str}")
        user_b = User(username=f"user_b_{u_str}")
        db.add(user_a)
        db.add(user_b)
        db.commit()

        # Track and Territory A
        track_a = Track(user_id=user_a.id, sport_type="running", geometry=WKTElement("LINESTRING(0 0, 1 1)", srid=4326))
        db.add(track_a)
        db.commit()
        terr_a = VirtualTerritory(track_id=track_a.id, owner_id=user_a.id, area_m2=100.0, geometry=WKTElement("POLYGON((0 0, 1 0, 1 1, 0 1, 0 0))", srid=4326), created_at=datetime.now(timezone.utc))
        db.add(terr_a)
        db.commit()

        # Track and Territory B
        track_b = Track(user_id=user_b.id, sport_type="running", geometry=WKTElement("LINESTRING(2 2, 3 3)", srid=4326))
        db.add(track_b)
        db.commit()
        terr_b = VirtualTerritory(track_id=track_b.id, owner_id=user_b.id, area_m2=100.0, geometry=WKTElement("POLYGON((2 2, 3 2, 3 3, 2 3, 2 2))", srid=4326), created_at=datetime.now(timezone.utc))
        db.add(terr_b)
        db.commit()

        # Test GET /geojson/territories as user A
        from fastapi.testclient import TestClient
        from app.main import app
        client_a = TestClient(app, headers={"X-User": user_a.username})
        
        resp_a = client_a.get("/geojson/territories")
        assert resp_a.status_code == 200
        data_a = resp_a.json()
        
        feat_a = next(f for f in data_a["features"] if f["properties"]["id"] == terr_a.id)
        feat_b = next(f for f in data_a["features"] if f["properties"]["id"] == terr_b.id)
        
        assert feat_a["properties"]["is_mine"] is True
        assert feat_b["properties"]["is_mine"] is False

        # Test GET /geojson/territories as user B
        client_b = TestClient(app, headers={"X-User": user_b.username})
        resp_b = client_b.get("/geojson/territories")
        data_b = resp_b.json()
        
        feat_a_b = next(f for f in data_b["features"] if f["properties"]["id"] == terr_a.id)
        feat_b_b = next(f for f in data_b["features"] if f["properties"]["id"] == terr_b.id)
        
        assert feat_a_b["properties"]["is_mine"] is False
        assert feat_b_b["properties"]["is_mine"] is True

        # Test GET /territories as user A
        list_resp_a = client_a.get("/territories")
        list_data_a = list_resp_a.json()
        list_a = next(t for t in list_data_a if t["id"] == terr_a.id)
        list_b = next(t for t in list_data_a if t["id"] == terr_b.id)
        assert list_a["is_mine"] is True
        assert list_b["is_mine"] is False

    finally:
        db.close()

def test_territory_is_multipolygon():
    from app.database import SessionLocal
    from app.models.territory import VirtualTerritory
    from fastapi.testclient import TestClient
    from app.main import app

    client = TestClient(app, headers={"X-User": "test-suite-multipolygon"})

    # Create track
    resp = client.post("/tracks", json={"sport_type": "running"})
    track_id = resp.json()["id"]

    # Add points
    client.post(f"/tracks/{track_id}/points", json={"latitude": 10.0, "longitude": 10.0, "timestamp": "2024-01-01T10:00:00Z"})
    client.post(f"/tracks/{track_id}/points", json={"latitude": 10.1, "longitude": 10.0, "timestamp": "2024-01-01T10:01:00Z"})
    client.post(f"/tracks/{track_id}/points", json={"latitude": 10.1, "longitude": 10.1, "timestamp": "2024-01-01T10:02:00Z"})
    client.post(f"/tracks/{track_id}/points", json={"latitude": 10.0, "longitude": 10.1, "timestamp": "2024-01-01T10:03:00Z"})
    client.post(f"/tracks/{track_id}/points", json={"latitude": 10.0, "longitude": 10.0, "timestamp": "2024-01-01T10:04:00Z"})
    client.post(f"/tracks/{track_id}/finish")

    # Create territory
    terr_resp = client.post(f"/tracks/{track_id}/territory")
    assert terr_resp.status_code == 201

    # Verify via DB
    db = SessionLocal()
    try:
        from sqlalchemy import text
        res = db.execute(text("SELECT ST_GeometryType(geometry) as geom_type FROM virtual_territories WHERE track_id = :tid"), {"tid": track_id}).mappings().first()
        assert res["geom_type"] == "ST_MultiPolygon"
    finally:
        db.close()
