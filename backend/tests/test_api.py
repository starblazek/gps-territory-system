import pytest
from datetime import datetime, timezone, timedelta
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def test_health_check():
    """Verify GET /health returns status ok."""
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_openapi_docs_available():
    """Verify OpenAPI schema and docs are available."""
    response = client.get("/openapi.json")
    assert response.status_code == 200
    data = response.json()
    assert "/health" in data["paths"]
    assert "/tracks" in data["paths"]
    assert "/tracks/{track_id}/points" in data["paths"]


def test_create_track():
    """Verify POST /tracks creates a track."""
    response = client.post("/tracks", json={"sport_type": "running"})
    assert response.status_code == 201
    data = response.json()
    assert "id" in data
    assert data["sport_type"] == "running"
    assert data["status"] == "active"
    assert "started_at" in data
    assert "user_id" in data


def test_add_gps_point():
    """Verify POST /tracks/{track_id}/points adds a point with correct coordinate order."""
    # 1. Create a track
    track_resp = client.post("/tracks", json={"sport_type": "cycling"})
    assert track_resp.status_code == 201
    track_id = track_resp.json()["id"]

    # 2. Add GPS point: latitude = 51.7681, longitude = 55.0972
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
    """Verify adding point to non-existent track returns 404."""
    point_payload = {
        "latitude": 51.7681,
        "longitude": 55.0972,
        "timestamp": "2026-09-25T01:20:00Z",
    }
    response = client.post("/tracks/999999/points", json=point_payload)
    assert response.status_code == 404
    assert "not found" in response.json()["detail"].lower()


def test_invalid_coordinates_validation():
    """Verify Pydantic validation rejects invalid coordinates."""
    track_resp = client.post("/tracks", json={"sport_type": "running"})
    track_id = track_resp.json()["id"]

    # Latitude out of bounds (> 90)
    response = client.post(
        f"/tracks/{track_id}/points",
        json={
            "latitude": 95.0,
            "longitude": 55.0,
            "timestamp": "2026-09-25T01:20:00Z",
        },
    )
    assert response.status_code == 422


def test_synthetic_track_with_multiple_points():
    """Verify creating a track and populating it with 15 synthetic sequential GPS points."""
    track_resp = client.post("/tracks", json={"sport_type": "running"})
    assert track_resp.status_code == 201
    track_id = track_resp.json()["id"]

    start_lat = 51.7681
    start_lon = 55.0972
    start_time = datetime(2026, 9, 25, 6, 0, 0, tzinfo=timezone.utc)

    points_created = []
    for i in range(15):
        payload = {
            "latitude": round(start_lat + (i * 0.0002), 6),
            "longitude": round(start_lon + (i * 0.0003), 6),
            "timestamp": (start_time + timedelta(seconds=i * 5)).isoformat(),
            "accuracy": round(5.0 + (i % 3) * 0.5, 1),
            "speed": round(3.0 + (i % 4) * 0.2, 1),
        }
        res = client.post(f"/tracks/{track_id}/points", json=payload)
        assert res.status_code == 201
        points_created.append(res.json())

    assert len(points_created) == 15
    assert points_created[0]["latitude"] == 51.7681
    assert points_created[0]["longitude"] == 55.0972
    assert points_created[-1]["latitude"] == round(51.7681 + (14 * 0.0002), 6)
    assert points_created[-1]["longitude"] == round(55.0972 + (14 * 0.0003), 6)
