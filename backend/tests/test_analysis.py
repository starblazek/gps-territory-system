import pytest
from datetime import datetime, timezone, timedelta
from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app, headers={"X-User": "test-suite"})


def _create_territory(coords: list[tuple[float, float]]) -> int:
    track_resp = client.post("/tracks", json={"sport_type": "running"})
    track_id = track_resp.json()["id"]
    base_time = datetime(2026, 9, 25, 10, 0, 0, tzinfo=timezone.utc)
    for i, (lat, lon) in enumerate(coords):
        client.post(f"/tracks/{track_id}/points", json={
            "latitude": lat,
            "longitude": lon,
            "timestamp": (base_time + timedelta(seconds=i * 10)).isoformat(),
        })
    client.post(f"/tracks/{track_id}/finish")
    terr_resp = client.post(f"/tracks/{track_id}/territory")
    assert terr_resp.status_code == 201
    return terr_resp.json()["id"]


@pytest.fixture(scope="module")
def territory_a():
    """Square 0 to 0.01"""
    return _create_territory([
        (0.000, 0.000), (0.010, 0.000), (0.010, 0.010), (0.000, 0.010), (0.000, 0.000)
    ])


@pytest.fixture(scope="module")
def territory_b_no_intersect():
    """Square 0.02 to 0.03"""
    return _create_territory([
        (0.020, 0.020), (0.030, 0.020), (0.030, 0.030), (0.020, 0.030), (0.020, 0.020)
    ])


@pytest.fixture(scope="module")
def territory_c_partial():
    """Square 0.005 to 0.015"""
    return _create_territory([
        (0.005, 0.005), (0.015, 0.005), (0.015, 0.015), (0.005, 0.015), (0.005, 0.005)
    ])


@pytest.fixture(scope="module")
def territory_d_contained():
    """Square 0.002 to 0.008"""
    return _create_territory([
        (0.002, 0.002), (0.008, 0.002), (0.008, 0.008), (0.002, 0.008), (0.002, 0.002)
    ])


@pytest.fixture(scope="module")
def territory_e_touch():
    """Square 0.01 to 0.02 (touches A on the eastern/northern edge)"""
    return _create_territory([
        (0.010, 0.000), (0.020, 0.000), (0.020, 0.010), (0.010, 0.010), (0.010, 0.000)
    ])


def test_analysis_no_intersection(territory_a, territory_b_no_intersect):
    resp = client.get(f"/territories/{territory_a}/intersection/{territory_b_no_intersect}")
    assert resp.status_code == 200
    data = resp.json()
    assert data["intersects"] is False
    assert data["intersection_area_m2"] == 0.0
    assert data["percent_of_a"] == 0.0
    assert data["percent_of_b"] == 0.0


def test_analysis_partial_intersection(territory_a, territory_c_partial):
    resp = client.get(f"/territories/{territory_a}/intersection/{territory_c_partial}")
    assert resp.status_code == 200
    data = resp.json()
    assert data["intersects"] is True
    assert data["intersection_area_m2"] > 0.0
    # The overlap is from 0.005 to 0.010, which is 1/4 of the area of A (0.01 x 0.01)
    assert data["percent_of_a"] == pytest.approx(25.0, abs=2.0)
    assert data["percent_of_b"] == pytest.approx(25.0, abs=2.0)


def test_analysis_contained(territory_a, territory_d_contained):
    resp = client.get(f"/territories/{territory_a}/intersection/{territory_d_contained}")
    assert resp.status_code == 200
    data = resp.json()
    assert data["intersects"] is True
    # D is 0.006 x 0.006. A is 0.010 x 0.010. Area ratio is ~36%.
    assert data["percent_of_a"] == pytest.approx(36.0, abs=2.0)
    assert data["percent_of_b"] == pytest.approx(100.0, abs=2.0)


def test_analysis_boundary_touch(territory_a, territory_e_touch):
    # A goes up to lat 0.010, E starts at lat 0.010.
    resp = client.get(f"/territories/{territory_a}/intersection/{territory_e_touch}")
    assert resp.status_code == 200
    data = resp.json()
    # PostGIS considers a shared boundary as an intersection (intersects=True)
    assert data["intersects"] is True
    # But the area of a line is 0
    assert data["intersection_area_m2"] == 0.0
    assert data["percent_of_a"] == 0.0
    assert data["percent_of_b"] == 0.0


def test_analysis_same_id(territory_a):
    resp = client.get(f"/territories/{territory_a}/intersection/{territory_a}")
    assert resp.status_code == 400


def test_analysis_missing_territory(territory_a):
    resp = client.get(f"/territories/{territory_a}/intersection/999999")
    assert resp.status_code == 404
