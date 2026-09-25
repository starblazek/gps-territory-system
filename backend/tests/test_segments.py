import pytest
from datetime import datetime, timezone, timedelta
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)

def _create_track_with_points(points) -> int:
    track_resp = client.post("/tracks", json={"sport_type": "running"})
    track_id = track_resp.json()["id"]
    for lat, lon, dt in points:
        client.post(f"/tracks/{track_id}/points", json={
            "latitude": lat,
            "longitude": lon,
            "timestamp": dt.isoformat(),
        })
    # finishing track is optional for segment analysis but let's do it to be consistent
    client.post(f"/tracks/{track_id}/finish")
    return track_id

def test_segments_normal():
    base_time = datetime(2026, 9, 25, 10, 0, 0, tzinfo=timezone.utc)
    # Move ~111 meters North (0.001 degree lat)
    points = [
        (51.000, 55.000, base_time),
        (51.001, 55.000, base_time + timedelta(seconds=10)),
        (51.002, 55.000, base_time + timedelta(seconds=20)),
    ]
    track_id = _create_track_with_points(points)
    
    resp = client.get(f"/tracks/{track_id}/segments")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 2
    
    seg1 = data[0]
    assert seg1["time_delta_s"] == 10.0
    assert seg1["distance_m"] > 110.0 and seg1["distance_m"] < 112.0
    assert seg1["calculated_speed_mps"] > 11.0 and seg1["calculated_speed_mps"] < 11.2
    
    seg2 = data[1]
    assert seg2["time_delta_s"] == 10.0
    
    # Check ordering
    assert seg1["point_to_id"] == seg2["point_from_id"]

def test_segments_less_than_two_points():
    base_time = datetime(2026, 9, 25, 10, 0, 0, tzinfo=timezone.utc)
    points = [(51.000, 55.000, base_time)]
    track_id = _create_track_with_points(points)
    
    resp = client.get(f"/tracks/{track_id}/segments")
    assert resp.status_code == 200
    assert resp.json() == []

def test_segments_zero_distance():
    base_time = datetime(2026, 9, 25, 10, 0, 0, tzinfo=timezone.utc)
    points = [
        (51.000, 55.000, base_time),
        (51.000, 55.000, base_time + timedelta(seconds=10)),
    ]
    track_id = _create_track_with_points(points)
    
    resp = client.get(f"/tracks/{track_id}/segments")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 1
    assert data[0]["distance_m"] == 0.0
    assert data[0]["time_delta_s"] == 10.0
    assert data[0]["calculated_speed_mps"] == 0.0

def test_segments_zero_time_delta():
    base_time = datetime(2026, 9, 25, 10, 0, 0, tzinfo=timezone.utc)
    points = [
        (51.000, 55.000, base_time),
        (51.001, 55.000, base_time), # Same timestamp
    ]
    track_id = _create_track_with_points(points)
    
    resp = client.get(f"/tracks/{track_id}/segments")
    assert resp.status_code == 200
    data = resp.json()
    assert len(data) == 1
    assert data[0]["distance_m"] > 0
    assert data[0]["time_delta_s"] == 0.0
    assert data[0]["calculated_speed_mps"] is None  # Handled safely

def test_segments_track_not_found():
    resp = client.get("/tracks/999999/segments")
    assert resp.status_code == 404
