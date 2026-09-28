import statistics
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


def test_features_not_found():
    resp = client.get("/tracks/999999/features")
    assert resp.status_code == 404


def test_features_zero_points():
    track_resp = client.post("/tracks", json={"sport_type": "running"})
    track_id = track_resp.json()["id"]
    client.post(f"/tracks/{track_id}/finish")
    
    resp = client.get(f"/tracks/{track_id}/features")
    assert resp.status_code == 200
    data = resp.json()
    assert data["points_count"] == 0
    assert data["segments_count"] == 0
    assert data["speed_std_mps"] is None
    assert data["average_accuracy_m"] is None
    assert data["max_accuracy_m"] is None
    assert data["segments_with_issues"] == 0


def test_features_one_point():
    base_time = datetime(2026, 9, 25, 10, 0, 0, tzinfo=timezone.utc)
    track_id = _create_track_with_points([(51.0, 55.0, base_time, 10.0)])
    
    resp = client.get(f"/tracks/{track_id}/features")
    assert resp.status_code == 200
    data = resp.json()
    assert data["points_count"] == 1
    assert data["segments_count"] == 0
    assert data["duration_s"] == 0
    assert data["average_accuracy_m"] == 10.0
    assert data["max_accuracy_m"] == 10.0
    assert data["speed_std_mps"] is None


def test_features_two_points():
    base_time = datetime(2026, 9, 25, 10, 0, 0, tzinfo=timezone.utc)
    points = [
        (51.000, 55.000, base_time, 10.0),
        (51.001, 55.000, base_time + timedelta(seconds=10), 20.0),
    ]
    track_id = _create_track_with_points(points)
    
    resp = client.get(f"/tracks/{track_id}/features")
    assert resp.status_code == 200
    data = resp.json()
    assert data["points_count"] == 2
    assert data["segments_count"] == 1
    assert data["average_accuracy_m"] == 15.0
    assert data["max_accuracy_m"] == 20.0
    assert data["speed_std_mps"] is None  # Only 1 speed, std needs 2


def test_features_null_accuracy():
    base_time = datetime(2026, 9, 25, 10, 0, 0, tzinfo=timezone.utc)
    points = [
        (51.000, 55.000, base_time, None), # accuracy is explicitly null if omitted or passed None
        (51.001, 55.000, base_time + timedelta(seconds=10)), # no accuracy
    ]
    track_id = _create_track_with_points(points)
    
    resp = client.get(f"/tracks/{track_id}/features")
    assert resp.status_code == 200
    data = resp.json()
    assert data["average_accuracy_m"] is None
    assert data["max_accuracy_m"] is None


def test_features_zero_time_delta():
    base_time = datetime(2026, 9, 25, 10, 0, 0, tzinfo=timezone.utc)
    points = [
        (51.000, 55.000, base_time, 5.0),
        (51.001, 55.000, base_time, 5.0), # Same time -> dt=0
        (51.002, 55.000, base_time + timedelta(seconds=10), 5.0),
    ]
    track_id = _create_track_with_points(points)
    
    resp = client.get(f"/tracks/{track_id}/features")
    assert resp.status_code == 200
    data = resp.json()
    assert data["points_count"] == 3
    assert data["segments_count"] == 2
    # First segment has dt=0 -> speed None -> excluded from std
    # Second segment has dt=10 -> valid speed
    # We only have 1 valid speed, so std should be None
    assert data["speed_std_mps"] is None


def test_features_normal_track_and_consistency():
    base_time = datetime(2026, 9, 25, 10, 0, 0, tzinfo=timezone.utc)
    points = [
        (51.000, 55.000, base_time, 10.0),
        (51.001, 55.000, base_time + timedelta(seconds=10), 20.0), # Seg 1: ~11 m/s
        (51.002, 55.000, base_time + timedelta(seconds=20), 10.0), # Seg 2: ~11 m/s
        (51.004, 55.000, base_time + timedelta(seconds=60), 60.0), # Seg 3: dt=40s, LOW_ACCURACY
    ]
    track_id = _create_track_with_points(points)
    
    val_resp = client.get(f"/tracks/{track_id}/validation")
    feat_resp = client.get(f"/tracks/{track_id}/features")
    
    assert val_resp.status_code == 200
    assert feat_resp.status_code == 200
    
    val_data = val_resp.json()
    feat_data = feat_resp.json()
    
    # Check consistency
    assert feat_data["points_count"] == val_data["points_count"]
    assert feat_data["segments_count"] == val_data["segments_count"]
    assert feat_data["total_distance_m"] == val_data["total_distance_m"]
    assert feat_data["duration_s"] == val_data["duration_s"]
    assert feat_data["average_speed_mps"] == val_data["average_speed_mps"]
    assert feat_data["max_speed_mps"] == val_data["max_speed_mps"]
    assert feat_data["segments_with_issues"] == val_data["segments_with_issues"]
    assert feat_data["impossible_speed_count"] == val_data["impossible_speed_count"]
    assert feat_data["large_time_gap_count"] == val_data["large_time_gap_count"]
    assert feat_data["low_accuracy_count"] == val_data["low_accuracy_count"]
    
    # Check new ML features
    assert feat_data["average_accuracy_m"] == sum([10.0, 20.0, 10.0, 60.0]) / 4
    assert feat_data["max_accuracy_m"] == 60.0
    assert feat_data["speed_std_mps"] is not None
    assert feat_data["speed_std_mps"] > 0
