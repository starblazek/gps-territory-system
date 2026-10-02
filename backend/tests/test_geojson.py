import pytest
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app, headers={"X-User": "test-suite-geojson"})

def test_get_tracks():
    # Create an empty track via API
    response = client.post("/tracks", json={"sport_type": "running"})
    assert response.status_code == 201
    track_id = response.json()["id"]

    # Get tracks list
    get_response = client.get("/tracks")
    assert get_response.status_code == 200
    tracks = get_response.json()
    assert isinstance(tracks, list)
    assert any(t["id"] == track_id for t in tracks)


def test_get_geojson_tracks_and_territories():
    # Create track and point
    response = client.post("/tracks", json={"sport_type": "running"})
    assert response.status_code == 201
    track_id = response.json()["id"]

    client.post(f"/tracks/{track_id}/points", json={
        "latitude": 55.75, "longitude": 37.61, "timestamp": "2024-01-01T10:00:00Z"
    })
    client.post(f"/tracks/{track_id}/points", json={
        "latitude": 55.76, "longitude": 37.62, "timestamp": "2024-01-01T10:05:00Z"
    })
    client.post(f"/tracks/{track_id}/points", json={
        "latitude": 55.75, "longitude": 37.63, "timestamp": "2024-01-01T10:10:00Z"
    })
    client.post(f"/tracks/{track_id}/points", json={
        "latitude": 55.74, "longitude": 37.62, "timestamp": "2024-01-01T10:15:00Z"
    })
    client.post(f"/tracks/{track_id}/points", json={
        "latitude": 55.75, "longitude": 37.61, "timestamp": "2024-01-01T10:20:00Z"
    })

    client.post(f"/tracks/{track_id}/finish")

    # Get tracks geojson
    geojson_res = client.get("/geojson/tracks")
    assert geojson_res.status_code == 200
    data = geojson_res.json()
    assert data["type"] == "FeatureCollection"
    assert isinstance(data["features"], list)
    
    # Assert track is there
    feature = next((f for f in data["features"] if f["properties"]["id"] == track_id), None)
    assert feature is not None
    assert feature["geometry"]["type"] == "LineString"
    
    # Create territory
    terr_res = client.post(f"/tracks/{track_id}/territory")
    if terr_res.status_code != 201:
        print(terr_res.json())
    assert terr_res.status_code == 201

    # Get territories geojson
    terr_geojson_res = client.get("/geojson/territories")
    assert terr_geojson_res.status_code == 200
    terr_data = terr_geojson_res.json()
    assert terr_data["type"] == "FeatureCollection"
    
    terr_feature = next((f for f in terr_data["features"] if f["properties"]["track_id"] == track_id), None)
    assert terr_feature is not None
    assert terr_feature["geometry"]["type"] == "MultiPolygon"
    assert "is_mine" in terr_feature["properties"]
    assert terr_feature["properties"]["is_mine"] is True
