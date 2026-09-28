"""
Stage 7.1 — Dataset Generation for GPS Track Anomaly Detection.

Generates a reproducible dataset of normal and anomaly-augmented GPS tracks
using the existing feature engineering pipeline (Stage 7.0).

Seeds:
    SPLIT_SEED = 42          — for train/test group split
    AUGMENTATION_SEED = 137  — for synthetic anomaly generation

Dataset structure:
    160 train normal + 40 test normal + 160 test anomaly = 360 rows
"""
import csv
import math
import random
import copy
from dataclasses import dataclass, field
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Optional

from fastapi.testclient import TestClient

from app.main import app
from app.database import SessionLocal
from app.models.user import User

SPLIT_SEED = 42
AUGMENTATION_SEED = 137

TOTAL_SOURCE_TRACKS = 200
TRAIN_SIZE = 160
TEST_SIZE = 40

ANOMALY_TYPES = [
    "SPEED_ANOMALY",
    "LARGE_TIME_GAP",
    "GPS_ACCURACY_DEGRADATION",
    "IRREGULAR_SAMPLING",
]

ML_FEATURE_COLUMNS = [
    "points_count",
    "total_distance_m",
    "duration_s",
    "max_speed_mps",
    "speed_std_mps",
    "average_accuracy_m",
    "max_accuracy_m",
]

METADATA_COLUMNS = [
    "dataset_split",
    "source_track_id",
    "variant_id",
    "anomaly_type",
    "is_anomaly",
    "augmentation_seed",
]

ALL_COLUMNS = METADATA_COLUMNS + ML_FEATURE_COLUMNS


@dataclass
class GpsPoint:
    latitude: float
    longitude: float
    timestamp: datetime
    accuracy: Optional[float] = None


@dataclass
class NormalTrackSpec:
    """Specification for generating a single normal GPS track."""
    source_id: int
    points: list[GpsPoint] = field(default_factory=list)


def _generate_normal_track_points(rng: random.Random, track_index: int) -> list[GpsPoint]:
    """
    Generate a realistic normal GPS track (walking/running).

    Each track starts at a slightly different location and follows a random walk
    with realistic speed (1–4 m/s), 1–2 second intervals, and GPS accuracy 3–25 m.
    """
    # Base location: vary by track_index to get spatial diversity
    base_lat = 51.0 + (track_index % 20) * 0.005
    base_lon = 55.0 + (track_index // 20) * 0.005

    num_points = rng.randint(30, 80)
    points = []

    lat = base_lat
    lon = base_lon
    t = datetime(2026, 1, 1, 8, 0, 0, tzinfo=timezone.utc) + timedelta(hours=track_index * 2)

    for i in range(num_points):
        accuracy = round(rng.uniform(3.0, 25.0), 1)
        points.append(GpsPoint(latitude=lat, longitude=lon, timestamp=t, accuracy=accuracy))

        # Move: realistic walking speed 1–4 m/s
        dt_seconds = rng.uniform(1.0, 3.0)
        speed_mps = rng.uniform(1.0, 4.0)
        distance_m = speed_mps * dt_seconds

        # Convert distance to degree offset (approx at lat ~51°)
        # 1 degree lat ≈ 111320 m, 1 degree lon ≈ 111320 * cos(lat) m
        bearing = rng.uniform(0, 2 * math.pi)
        dlat = (distance_m * math.cos(bearing)) / 111320.0
        dlon = (distance_m * math.sin(bearing)) / (111320.0 * math.cos(math.radians(lat)))

        lat += dlat
        lon += dlon
        t += timedelta(seconds=dt_seconds)

    return points


# ---------------------------------------------------------------------------
# Anomaly generators: operate on a COPY of the point list, return modified list
# ---------------------------------------------------------------------------

def _inject_speed_anomaly(points: list[GpsPoint], rng: random.Random) -> list[GpsPoint]:
    """
    SPEED_ANOMALY: randomly either teleport a point (coordinate shift)
    or compress a timestamp to create impossibly high speed.
    """
    pts = copy.deepcopy(points)
    if len(pts) < 3:
        return pts

    variant = rng.choice(["coordinate_shift", "timestamp_compress"])
    idx = rng.randint(1, len(pts) - 2)

    if variant == "coordinate_shift":
        # Shift one point 5–30 km away
        shift_km = rng.uniform(5.0, 30.0)
        bearing = rng.uniform(0, 2 * math.pi)
        dlat = (shift_km * 1000 * math.cos(bearing)) / 111320.0
        dlon = (shift_km * 1000 * math.sin(bearing)) / (111320.0 * math.cos(math.radians(pts[idx].latitude)))
        pts[idx].latitude += dlat
        pts[idx].longitude += dlon
    else:
        # Compress timestamp: make point[idx] almost simultaneous with point[idx-1]
        pts[idx].timestamp = pts[idx - 1].timestamp + timedelta(milliseconds=100)

    return pts


def _inject_large_time_gap(points: list[GpsPoint], rng: random.Random) -> list[GpsPoint]:
    """
    LARGE_TIME_GAP: insert a large temporal gap (60–600 seconds) at a random position
    without changing coordinates.
    """
    pts = copy.deepcopy(points)
    if len(pts) < 3:
        return pts

    idx = rng.randint(1, len(pts) - 2)
    gap = timedelta(seconds=rng.uniform(120, 600))

    # Shift all subsequent timestamps forward
    for i in range(idx, len(pts)):
        pts[i].timestamp += gap

    return pts


def _inject_accuracy_degradation(points: list[GpsPoint], rng: random.Random) -> list[GpsPoint]:
    """
    GPS_ACCURACY_DEGRADATION: set accuracy to 100–200 m for 30–50% of points.
    Coordinates and timestamps remain unchanged.
    """
    pts = copy.deepcopy(points)
    fraction = rng.uniform(0.3, 0.5)
    n_affected = max(1, int(len(pts) * fraction))
    indices = rng.sample(range(len(pts)), n_affected)

    for i in indices:
        pts[i].accuracy = round(rng.uniform(100.0, 200.0), 1)

    return pts


def _inject_irregular_sampling(points: list[GpsPoint], rng: random.Random) -> list[GpsPoint]:
    """
    IRREGULAR_SAMPLING: redistribute time deltas randomly while preserving
    approximate total duration. Creates at least one very short interval
    that produces high calculated speed.
    """
    pts = copy.deepcopy(points)
    if len(pts) < 4:
        return pts

    # Collect original time deltas
    deltas = []
    for i in range(1, len(pts)):
        dt = (pts[i].timestamp - pts[i - 1].timestamp).total_seconds()
        deltas.append(max(dt, 0.1))

    total_time = sum(deltas)

    # Generate irregular deltas: a few very short, a few very long
    new_deltas = []
    n = len(deltas)
    for i in range(n):
        new_deltas.append(rng.uniform(0.01, 1.0))

    # Normalize to preserve total time
    scale = total_time / sum(new_deltas)
    new_deltas = [d * scale for d in new_deltas]

    # Ensure at least one very short delta (< 0.5s) for high speed
    shortest_idx = rng.randint(0, n - 1)
    stolen = new_deltas[shortest_idx] - 0.1
    new_deltas[shortest_idx] = 0.1
    # Distribute stolen time to a random other delta
    give_idx = (shortest_idx + 1) % n
    new_deltas[give_idx] += stolen

    # Rebuild timestamps
    base_time = pts[0].timestamp
    for i in range(1, len(pts)):
        base_time += timedelta(seconds=new_deltas[i - 1])
        pts[i].timestamp = base_time

    return pts


ANOMALY_GENERATORS = {
    "SPEED_ANOMALY": _inject_speed_anomaly,
    "LARGE_TIME_GAP": _inject_large_time_gap,
    "GPS_ACCURACY_DEGRADATION": _inject_accuracy_degradation,
    "IRREGULAR_SAMPLING": _inject_irregular_sampling,
}


def _create_track_via_api(client: TestClient, points: list[GpsPoint]) -> int:
    """Create a track, add all points, finish it, return track_id."""
    resp = client.post("/tracks", json={"sport_type": "running"})
    assert resp.status_code == 201, f"Failed to create track: {resp.text}"
    track_id = resp.json()["id"]

    for pt in points:
        payload = {
            "latitude": pt.latitude,
            "longitude": pt.longitude,
            "timestamp": pt.timestamp.isoformat(),
        }
        if pt.accuracy is not None:
            payload["accuracy"] = pt.accuracy
        resp = client.post(f"/tracks/{track_id}/points", json=payload)
        assert resp.status_code == 201, f"Failed to add point: {resp.text}"

    resp = client.post(f"/tracks/{track_id}/finish")
    assert resp.status_code == 200, f"Failed to finish track: {resp.text}"

    return track_id


def _extract_features(client: TestClient, track_id: int) -> dict:
    """Extract ML features via GET /tracks/{track_id}/features."""
    resp = client.get(f"/tracks/{track_id}/features")
    assert resp.status_code == 200, f"Failed to get features for track {track_id}: {resp.text}"
    data = resp.json()
    return {col: data.get(col) for col in ML_FEATURE_COLUMNS}


def generate_dataset(output_path: Optional[str] = None) -> list[dict]:
    """
    Generate the full dataset: 360 rows (160 train + 40 test normal + 160 test anomaly).

    Returns the dataset as a list of dicts. If output_path is provided, also saves to CSV.
    """
    print("Initializing TestClient...")
    client = TestClient(app, headers={"X-User": "dataset-generator"})

    try:
        # Step 1: Generate 200 normal track point specifications
        print("Step 1: Generate 200 normal track point specifications")
        gen_rng = random.Random(AUGMENTATION_SEED)
        track_specs: list[NormalTrackSpec] = []
        for i in range(TOTAL_SOURCE_TRACKS):
            points = _generate_normal_track_points(gen_rng, i)
            track_specs.append(NormalTrackSpec(source_id=i, points=points))

        # Step 2: Group split by source_id using SPLIT_SEED
        all_source_ids = list(range(TOTAL_SOURCE_TRACKS))
        split_rng = random.Random(SPLIT_SEED)
        split_rng.shuffle(all_source_ids)
        train_source_ids = set(all_source_ids[:TRAIN_SIZE])
        test_source_ids = set(all_source_ids[TRAIN_SIZE:])

        assert len(train_source_ids) == TRAIN_SIZE
        assert len(test_source_ids) == TEST_SIZE
        assert train_source_ids.isdisjoint(test_source_ids)

        dataset: list[dict] = []

        # Step 3: Create train normal tracks
        print("Generating train normal tracks...")
        for i, spec in enumerate(track_specs):
            if spec.source_id not in train_source_ids:
                continue
            print(f"  Train track {i+1}/{TOTAL_SOURCE_TRACKS}...")
            track_id = _create_track_via_api(client, spec.points)
            features = _extract_features(client, track_id)
            row = {
                "dataset_split": "train",
                "source_track_id": spec.source_id,
                "variant_id": f"{spec.source_id}:NORMAL",
                "anomaly_type": "NORMAL",
                "is_anomaly": 0,
                "augmentation_seed": AUGMENTATION_SEED,
            }
            row.update(features)
            dataset.append(row)

        # Step 4: Create test normal tracks + anomaly variants
        print("Generating test tracks and variants...")
        aug_rng = random.Random(AUGMENTATION_SEED)
        for i, spec in enumerate(track_specs):
            if spec.source_id not in test_source_ids:
                continue

            print(f"  Test track {i+1}/{TOTAL_SOURCE_TRACKS}...")
            # Normal variant
            track_id = _create_track_via_api(client, spec.points)
            features = _extract_features(client, track_id)
            row = {
                "dataset_split": "test",
                "source_track_id": spec.source_id,
                "variant_id": f"{spec.source_id}:NORMAL",
                "anomaly_type": "NORMAL",
                "is_anomaly": 0,
                "augmentation_seed": AUGMENTATION_SEED,
            }
            row.update(features)
            dataset.append(row)

            # 4 anomaly variants
            for anomaly_type in ANOMALY_TYPES:
                generator = ANOMALY_GENERATORS[anomaly_type]
                anomaly_points = generator(spec.points, aug_rng)
                anomaly_track_id = _create_track_via_api(client, anomaly_points)
                anomaly_features = _extract_features(client, anomaly_track_id)
                anomaly_row = {
                    "dataset_split": "test",
                    "source_track_id": spec.source_id,
                    "variant_id": f"{spec.source_id}:{anomaly_type}",
                    "anomaly_type": anomaly_type,
                    "is_anomaly": 1,
                    "augmentation_seed": AUGMENTATION_SEED,
                }
                anomaly_row.update(anomaly_features)
                dataset.append(anomaly_row)

        # Step 5: Save to CSV
        if output_path is None:
            output_path = str(Path(__file__).resolve().parent.parent.parent / "dataset.csv")

        with open(output_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=ALL_COLUMNS)
            writer.writeheader()
            writer.writerows(dataset)

        return dataset

    finally:
        # Dataset tracks are disposable fixtures, never application data.
        with SessionLocal() as db:
            generated_user = db.query(User).filter(User.username == "dataset-generator").first()
            if generated_user is not None:
                db.delete(generated_user)
                db.commit()
