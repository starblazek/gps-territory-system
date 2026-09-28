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
    client.post(f"/tracks/{track_id}/finish")
    return track_id

def test_validation_not_found():
    resp = client.get("/tracks/999999/validation")
    assert resp.status_code == 404

def test_validation_zero_points():
    track_resp = client.post("/tracks", json={"sport_type": "running"})
    track_id = track_resp.json()["id"]
    client.post(f"/tracks/{track_id}/finish")
    
    resp = client.get(f"/tracks/{track_id}/validation")
    assert resp.status_code == 200
    data = resp.json()
    assert data["points_count"] == 0
    assert data["segments_count"] == 0
    assert data["max_speed_mps"] is None
    assert data["segments_with_issues"] == 0
    assert data["impossible_speed_count"] == 0

def test_validation_one_point():
    base_time = datetime(2026, 9, 25, 10, 0, 0, tzinfo=timezone.utc)
    track_id = _create_track_with_points([(51.0, 55.0, base_time)])
    
    resp = client.get(f"/tracks/{track_id}/validation")
    assert resp.status_code == 200
    data = resp.json()
    assert data["points_count"] == 1
    assert data["segments_count"] == 0
    assert data["max_speed_mps"] is None
    assert data["segments_with_issues"] == 0

def test_validation_two_points_normal():
    base_time = datetime(2026, 9, 25, 10, 0, 0, tzinfo=timezone.utc)
    points = [
        (51.000, 55.000, base_time, 10.0),
        (51.001, 55.000, base_time + timedelta(seconds=10), 10.0), # ~11m/s
    ]
    track_id = _create_track_with_points(points)
    
    resp = client.get(f"/tracks/{track_id}/validation")
    assert resp.status_code == 200
    data = resp.json()
    assert data["points_count"] == 2
    assert data["segments_count"] == 1
    assert data["max_speed_mps"] > 11.0 and data["max_speed_mps"] < 12.0
    assert data["segments_with_issues"] == 0
    assert data["impossible_speed_count"] == 0
    assert data["large_time_gap_count"] == 0
    assert data["low_accuracy_count"] == 0

def test_validation_track_with_multiple_issues():
    base_time = datetime(2026, 9, 25, 10, 0, 0, tzinfo=timezone.utc)
    # Seg 1: Normal
    # Seg 2: Impossible speed (111m in 2s = 55m/s)
    # Seg 3: Large time gap (dt = 35s)
    # Seg 4: Low accuracy on both sides
    points = [
        (51.000, 55.000, base_time, 10.0),
        (51.0001, 55.000, base_time + timedelta(seconds=10), 10.0), # Seg 1
        (51.0011, 55.000, base_time + timedelta(seconds=12), 10.0), # Seg 2 (dist ~111m, dt=2s)
        (51.0012, 55.000, base_time + timedelta(seconds=47), 10.0), # Seg 3 (dt=35s)
        (51.0013, 55.000, base_time + timedelta(seconds=57), 60.0), # Seg 4 (accuracy 60)
        (51.0014, 55.000, base_time + timedelta(seconds=67), 10.0), # Seg 5 (from 60 to 10 - also low accuracy)
    ]
    track_id = _create_track_with_points(points)
    
    resp = client.get(f"/tracks/{track_id}/validation")
    assert resp.status_code == 200
    data = resp.json()
    assert data["points_count"] == 6
    assert data["segments_count"] == 5
    assert data["segments_with_issues"] == 4
    assert data["impossible_speed_count"] == 1
    assert data["large_time_gap_count"] == 1
    assert data["low_accuracy_count"] == 2

def test_validation_segment_with_simultaneous_issues():
    base_time = datetime(2026, 9, 25, 10, 0, 0, tzinfo=timezone.utc)
    # Moving 0.01 deg (~1110m) in 31 seconds with accuracy 60 on both.
    # Speed = 35m/s (IMPOSSIBLE)
    # Gap = 31s (LARGE)
    # Acc = 60 (LOW)
    points = [
        (51.000, 55.000, base_time, 60.0),
        (51.010, 55.000, base_time + timedelta(seconds=31), 60.0),
    ]
    track_id = _create_track_with_points(points)
    
    resp = client.get(f"/tracks/{track_id}/validation")
    assert resp.status_code == 200
    data = resp.json()
    assert data["points_count"] == 2
    assert data["segments_count"] == 1
    assert data["segments_with_issues"] == 1
    assert data["impossible_speed_count"] == 1
    assert data["large_time_gap_count"] == 1
    assert data["low_accuracy_count"] == 1


def test_validation_duration_and_speed_calculation():
    base_time = datetime(2026, 9, 25, 10, 0, 0, tzinfo=timezone.utc)
    points = [
        (51.000, 55.000, base_time),
        (51.000, 55.000, base_time + timedelta(seconds=10)),
        (51.001, 55.000, base_time + timedelta(seconds=12)),
    ]
    track_id = _create_track_with_points(points)
    
    # Check /summary
    sum_resp = client.get(f"/tracks/{track_id}/summary")
    sum_data = sum_resp.json()
    assert sum_data["duration_seconds"] == 12
    assert sum_data["average_speed_mps"] is not None and sum_data["average_speed_mps"] > 0
    
    # Check /validation
    val_resp = client.get(f"/tracks/{track_id}/validation")
    val_data = val_resp.json()
    assert val_data["duration_s"] == 12
    assert val_data["average_speed_mps"] == sum_data["average_speed_mps"]

def test_validation_out_of_order_insertion():
    base_time = datetime(2026, 9, 25, 10, 0, 0, tzinfo=timezone.utc)
    # 3 points added out of order chronologically
    p1 = (51.000, 55.000, base_time)
    p3 = (51.001, 55.000, base_time + timedelta(seconds=12))
    p2 = (51.000, 55.000, base_time + timedelta(seconds=10))
    
    # Send them in mixed order: p2, p1, p3
    track_resp = client.post("/tracks", json={"sport_type": "running"})
    track_id = track_resp.json()["id"]
    for pt in [p2, p1, p3]:
        client.post(f"/tracks/{track_id}/points", json={
            "latitude": pt[0], "longitude": pt[1], "timestamp": pt[2].isoformat()
        })
    client.post(f"/tracks/{track_id}/finish")
    
    sum_resp = client.get(f"/tracks/{track_id}/summary")
    assert sum_resp.json()["duration_seconds"] == 12
