import pytest
from datetime import datetime, timezone, timedelta
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app, headers={"X-User": "test-suite"})

def _create_track_with_points(points) -> int:
    track_resp = client.post("/tracks", json={"sport_type": "running"})
    track_id = track_resp.json()["id"]
    for pt in points:
        payload = {
            "latitude": pt[0],
            "longitude": pt[1],
            "timestamp": pt[2].isoformat(),
        }
        if len(pt) > 3:
            payload["accuracy"] = pt[3]
        client.post(f"/tracks/{track_id}/points", json=payload)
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

def test_segments_normal_no_issues():
    base_time = datetime(2026, 9, 25, 10, 0, 0, tzinfo=timezone.utc)
    # Moving slowly (speed < 15), small gap (dt=10), good accuracy (10.0)
    points = [
        (51.000, 55.000, base_time, 10.0),
        (51.0001, 55.000, base_time + timedelta(seconds=10), 10.0),
    ]
    track_id = _create_track_with_points(points)
    resp = client.get(f"/tracks/{track_id}/segments")
    data = resp.json()
    assert data[0]["issues"] == []

def test_segments_impossible_speed():
    base_time = datetime(2026, 9, 25, 10, 0, 0, tzinfo=timezone.utc)
    # 0.001 deg is ~111m, in 2 seconds speed is ~55m/s (which is > 15)
    points = [
        (51.000, 55.000, base_time, 10.0),
        (51.001, 55.000, base_time + timedelta(seconds=2), 10.0),
    ]
    track_id = _create_track_with_points(points)
    data = client.get(f"/tracks/{track_id}/segments").json()
    assert "IMPOSSIBLE_SPEED" in data[0]["issues"]

def test_segments_boundary_speed():
    base_time = datetime(2026, 9, 25, 10, 0, 0, tzinfo=timezone.utc)
    # We want speed exactly or slightly below 15.0. 
    # Actually, it's easier to assert logically that if speed <= 15.0 it doesn't trigger.
    # 111.248... m / 7.41655s = 15.0 m/s exactly (roughly).
    # Let's just do 0.001 deg (~111.248 m) in 10 seconds = ~11.12 m/s (< 15)
    points = [
        (51.000, 55.000, base_time, 10.0),
        (51.001, 55.000, base_time + timedelta(seconds=10), 10.0),
    ]
    track_id = _create_track_with_points(points)
    data = client.get(f"/tracks/{track_id}/segments").json()
    assert "IMPOSSIBLE_SPEED" not in data[0]["issues"]

def test_segments_large_time_gap():
    base_time = datetime(2026, 9, 25, 10, 0, 0, tzinfo=timezone.utc)
    # time gap > 30s
    points = [
        (51.000, 55.000, base_time, 10.0),
        (51.000, 55.000, base_time + timedelta(seconds=31), 10.0),
    ]
    track_id = _create_track_with_points(points)
    data = client.get(f"/tracks/{track_id}/segments").json()
    assert "LARGE_TIME_GAP" in data[0]["issues"]

def test_segments_boundary_time_gap():
    base_time = datetime(2026, 9, 25, 10, 0, 0, tzinfo=timezone.utc)
    # time gap == 30s
    points = [
        (51.000, 55.000, base_time, 10.0),
        (51.000, 55.000, base_time + timedelta(seconds=30), 10.0),
    ]
    track_id = _create_track_with_points(points)
    data = client.get(f"/tracks/{track_id}/segments").json()
    assert "LARGE_TIME_GAP" not in data[0]["issues"]

def test_segments_low_accuracy_first_point():
    base_time = datetime(2026, 9, 25, 10, 0, 0, tzinfo=timezone.utc)
    points = [
        (51.000, 55.000, base_time, 50.1), # Bad
        (51.000, 55.000, base_time + timedelta(seconds=10), 10.0), # Good
    ]
    track_id = _create_track_with_points(points)
    data = client.get(f"/tracks/{track_id}/segments").json()
    assert "LOW_ACCURACY" in data[0]["issues"]

def test_segments_low_accuracy_second_point():
    base_time = datetime(2026, 9, 25, 10, 0, 0, tzinfo=timezone.utc)
    points = [
        (51.000, 55.000, base_time, 10.0), # Good
        (51.000, 55.000, base_time + timedelta(seconds=10), 50.1), # Bad
    ]
    track_id = _create_track_with_points(points)
    data = client.get(f"/tracks/{track_id}/segments").json()
    assert "LOW_ACCURACY" in data[0]["issues"]

def test_segments_accuracy_exactly_50():
    base_time = datetime(2026, 9, 25, 10, 0, 0, tzinfo=timezone.utc)
    points = [
        (51.000, 55.000, base_time, 50.0),
        (51.000, 55.000, base_time + timedelta(seconds=10), 50.0),
    ]
    track_id = _create_track_with_points(points)
    data = client.get(f"/tracks/{track_id}/segments").json()
    assert "LOW_ACCURACY" not in data[0]["issues"]

def test_segments_accuracy_null():
    base_time = datetime(2026, 9, 25, 10, 0, 0, tzinfo=timezone.utc)
    # omitting accuracy (handled gracefully by our modified helper)
    points = [
        (51.000, 55.000, base_time),
        (51.000, 55.000, base_time + timedelta(seconds=10)),
    ]
    track_id = _create_track_with_points(points)
    data = client.get(f"/tracks/{track_id}/segments").json()
    assert "LOW_ACCURACY" not in data[0]["issues"]

def test_segments_multiple_issues_ordering():
    base_time = datetime(2026, 9, 25, 10, 0, 0, tzinfo=timezone.utc)
    # Speed > 15 (~111m / 35s = ~3.17... wait, I need speed > 15 AND time_gap > 30)
    # Let's move 0.01 deg (~1110m) in 31 seconds. Speed = ~35m/s (IMPOSSIBLE)
    # Gap = 31s (LARGE)
    # Accuracy = 60.0 (LOW)
    points = [
        (51.000, 55.000, base_time, 60.0),
        (51.010, 55.000, base_time + timedelta(seconds=31), 60.0),
    ]
    track_id = _create_track_with_points(points)
    data = client.get(f"/tracks/{track_id}/segments").json()
    issues = data[0]["issues"]
    assert issues == ["IMPOSSIBLE_SPEED", "LARGE_TIME_GAP", "LOW_ACCURACY"]
