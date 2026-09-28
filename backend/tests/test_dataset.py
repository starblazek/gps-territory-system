"""
Tests for Stage 7.1 — Dataset Generation.

Validates dataset structure, split integrity, anomaly generation,
feature propagation, and reproducibility.
"""
import csv
import os
import tempfile
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import app
from app.services.dataset_generator import (
    generate_dataset,
    SPLIT_SEED,
    AUGMENTATION_SEED,
    TRAIN_SIZE,
    TEST_SIZE,
    TOTAL_SOURCE_TRACKS,
    ANOMALY_TYPES,
    ML_FEATURE_COLUMNS,
    METADATA_COLUMNS,
    ALL_COLUMNS,
    _generate_normal_track_points,
    _inject_speed_anomaly,
    _inject_large_time_gap,
    _inject_accuracy_degradation,
    _inject_irregular_sampling,
    _create_track_via_api,
    _extract_features,
    GpsPoint,
)

import random
import copy
from datetime import datetime, timezone, timedelta

client = TestClient(app, headers={"X-User": "test-suite"})


def _make_simple_normal_points(n=20):
    """Create a simple normal track with n points for anomaly testing."""
    rng = random.Random(999)
    pts = []
    lat, lon = 51.0, 55.0
    t = datetime(2026, 6, 1, 10, 0, 0, tzinfo=timezone.utc)
    for i in range(n):
        pts.append(GpsPoint(latitude=lat, longitude=lon, timestamp=t, accuracy=10.0))
        lat += 0.0001  # ~11m north
        t += timedelta(seconds=2.0)
    return pts


# ===== Dataset structure tests =====

def _generate_small_dataset():
    """Generate the full dataset to a temp file and return rows."""
    with tempfile.NamedTemporaryFile(mode="w", suffix=".csv", delete=False, newline="") as f:
        path = f.name
    try:
        rows = generate_dataset(output_path=path)
        # Also read back from CSV to verify file integrity
        with open(path, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            csv_rows = list(reader)
        return rows, csv_rows, path
    finally:
        pass  # Don't delete yet, caller can clean up


class TestDatasetStructure:
    """Tests that verify overall dataset structure and counts."""

    _dataset = None
    _csv_rows = None
    _path = None

    @classmethod
    def _ensure_dataset(cls):
        if cls._dataset is None:
            cls._dataset, cls._csv_rows, cls._path = _generate_small_dataset()

    def test_dataset_total_size(self):
        """Test 1: Dataset size = 360 rows."""
        self.__class__._ensure_dataset()
        assert len(self._dataset) == 360

    def test_train_size(self):
        """Test 2: Train = 160 rows."""
        self.__class__._ensure_dataset()
        train = [r for r in self._dataset if r["dataset_split"] == "train"]
        assert len(train) == 160

    def test_test_normal_size(self):
        """Test 3: Test normal = 40 rows."""
        self.__class__._ensure_dataset()
        test_normal = [r for r in self._dataset if r["dataset_split"] == "test" and r["is_anomaly"] == 0]
        assert len(test_normal) == 40

    def test_test_anomaly_size(self):
        """Test 4: Test anomaly = 160 rows."""
        self.__class__._ensure_dataset()
        test_anomaly = [r for r in self._dataset if r["dataset_split"] == "test" and r["is_anomaly"] == 1]
        assert len(test_anomaly) == 160

    def test_exactly_four_anomaly_types(self):
        """Test 5: Exactly 4 anomaly types."""
        self.__class__._ensure_dataset()
        anomaly_rows = [r for r in self._dataset if r["is_anomaly"] == 1]
        types = set(r["anomaly_type"] for r in anomaly_rows)
        assert types == {"SPEED_ANOMALY", "LARGE_TIME_GAP", "GPS_ACCURACY_DEGRADATION", "IRREGULAR_SAMPLING"}

    def test_40_variants_per_anomaly_type(self):
        """Test 6: 40 variants per anomaly type."""
        self.__class__._ensure_dataset()
        anomaly_rows = [r for r in self._dataset if r["is_anomaly"] == 1]
        for atype in ANOMALY_TYPES:
            count = sum(1 for r in anomaly_rows if r["anomaly_type"] == atype)
            assert count == 40, f"{atype} has {count} rows, expected 40"

    def test_no_source_track_id_in_both_splits(self):
        """Test 7: No source_track_id appears in both train and test."""
        self.__class__._ensure_dataset()
        train_ids = set(r["source_track_id"] for r in self._dataset if r["dataset_split"] == "train")
        test_ids = set(r["source_track_id"] for r in self._dataset if r["dataset_split"] == "test")
        assert train_ids.isdisjoint(test_ids), f"Overlap: {train_ids & test_ids}"

    def test_each_test_source_has_correct_variants(self):
        """Test 8: Every test source track has exactly 1 normal + 4 anomaly variants."""
        self.__class__._ensure_dataset()
        test_rows = [r for r in self._dataset if r["dataset_split"] == "test"]
        source_ids = set(r["source_track_id"] for r in test_rows)
        assert len(source_ids) == 40

        for sid in source_ids:
            sid_rows = [r for r in test_rows if r["source_track_id"] == sid]
            assert len(sid_rows) == 5, f"source_track_id={sid} has {len(sid_rows)} rows"
            normal_count = sum(1 for r in sid_rows if r["anomaly_type"] == "NORMAL")
            anomaly_count = sum(1 for r in sid_rows if r["anomaly_type"] != "NORMAL")
            assert normal_count == 1
            assert anomaly_count == 4

    def test_feature_columns_match(self):
        """Test 9: Feature columns exactly correspond to 7 ML features + metadata."""
        self.__class__._ensure_dataset()
        row = self._dataset[0]
        for col in ML_FEATURE_COLUMNS:
            assert col in row, f"Missing ML feature: {col}"
        for col in METADATA_COLUMNS:
            assert col in row, f"Missing metadata: {col}"

    def test_no_rule_derived_features(self):
        """Test 10: Rule-derived features absent from ML feature vector."""
        self.__class__._ensure_dataset()
        forbidden = ["impossible_speed_count", "large_time_gap_count", "low_accuracy_count", "segments_with_issues"]
        row = self._dataset[0]
        for col in forbidden:
            assert col not in ML_FEATURE_COLUMNS, f"Forbidden feature in ML columns: {col}"

    def test_no_average_speed(self):
        """Test 11: average_speed_mps absent."""
        assert "average_speed_mps" not in ML_FEATURE_COLUMNS

    def test_csv_matches_memory(self):
        """Verify CSV file matches in-memory dataset."""
        self.__class__._ensure_dataset()
        assert len(self._csv_rows) == len(self._dataset)


# ===== Reproducibility test =====

def test_reproducibility():
    """Test 12: Repeated generation with same seeds produces identical dataset."""
    with tempfile.NamedTemporaryFile(suffix=".csv", delete=False) as f1:
        path1 = f1.name
    with tempfile.NamedTemporaryFile(suffix=".csv", delete=False) as f2:
        path2 = f2.name
    try:
        ds1 = generate_dataset(output_path=path1)
        ds2 = generate_dataset(output_path=path2)

        assert len(ds1) == len(ds2)
        for r1, r2 in zip(ds1, ds2):
            assert r1["source_track_id"] == r2["source_track_id"]
            assert r1["anomaly_type"] == r2["anomaly_type"]
            assert r1["is_anomaly"] == r2["is_anomaly"]
            assert r1["dataset_split"] == r2["dataset_split"]
            for feat in ML_FEATURE_COLUMNS:
                v1, v2 = r1[feat], r2[feat]
                if v1 is None:
                    assert v2 is None, f"Feature {feat}: {v1} vs {v2}"
                else:
                    assert abs(float(v1) - float(v2)) < 1e-6, f"Feature {feat}: {v1} vs {v2}"
    finally:
        os.unlink(path1)
        os.unlink(path2)


# ===== Anomaly generator unit tests =====

def test_speed_anomaly_changes_features():
    """Test 13/14: SPEED_ANOMALY changes speed-related features."""
    pts = _make_simple_normal_points(20)
    rng = random.Random(42)
    anomaly_pts = _inject_speed_anomaly(pts, rng)

    normal_id = _create_track_via_api(client, pts)
    anomaly_id = _create_track_via_api(client, anomaly_pts)

    normal_feat = _extract_features(client, normal_id)
    anomaly_feat = _extract_features(client, anomaly_id)

    # At least one speed feature should change significantly
    speed_changed = (
        (anomaly_feat["max_speed_mps"] or 0) > (normal_feat["max_speed_mps"] or 0) * 2
        or (anomaly_feat["speed_std_mps"] or 0) > (normal_feat["speed_std_mps"] or 0) * 2
    )
    assert speed_changed, (
        f"SPEED_ANOMALY did not change speed features: "
        f"normal max_speed={normal_feat['max_speed_mps']}, anomaly max_speed={anomaly_feat['max_speed_mps']}"
    )


def test_large_time_gap_changes_features():
    """Test 13/14: LARGE_TIME_GAP changes duration."""
    pts = _make_simple_normal_points(20)
    rng = random.Random(42)
    anomaly_pts = _inject_large_time_gap(pts, rng)

    normal_id = _create_track_via_api(client, pts)
    anomaly_id = _create_track_via_api(client, anomaly_pts)

    normal_feat = _extract_features(client, normal_id)
    anomaly_feat = _extract_features(client, anomaly_id)

    assert (anomaly_feat["duration_s"] or 0) > (normal_feat["duration_s"] or 0) + 60, (
        f"LARGE_TIME_GAP did not increase duration: "
        f"normal={normal_feat['duration_s']}, anomaly={anomaly_feat['duration_s']}"
    )


def test_accuracy_degradation_changes_features():
    """Test 13/14: GPS_ACCURACY_DEGRADATION changes accuracy features."""
    pts = _make_simple_normal_points(20)
    rng = random.Random(42)
    anomaly_pts = _inject_accuracy_degradation(pts, rng)

    normal_id = _create_track_via_api(client, pts)
    anomaly_id = _create_track_via_api(client, anomaly_pts)

    normal_feat = _extract_features(client, normal_id)
    anomaly_feat = _extract_features(client, anomaly_id)

    assert (anomaly_feat["average_accuracy_m"] or 0) > (normal_feat["average_accuracy_m"] or 0) * 2, (
        f"GPS_ACCURACY_DEGRADATION did not change accuracy: "
        f"normal avg={normal_feat['average_accuracy_m']}, anomaly avg={anomaly_feat['average_accuracy_m']}"
    )
    assert (anomaly_feat["max_accuracy_m"] or 0) > 50.0, (
        f"GPS_ACCURACY_DEGRADATION max_accuracy too low: {anomaly_feat['max_accuracy_m']}"
    )


def test_irregular_sampling_changes_features():
    """Test 13/14: IRREGULAR_SAMPLING changes speed variability."""
    pts = _make_simple_normal_points(20)
    rng = random.Random(42)
    anomaly_pts = _inject_irregular_sampling(pts, rng)

    normal_id = _create_track_via_api(client, pts)
    anomaly_id = _create_track_via_api(client, anomaly_pts)

    normal_feat = _extract_features(client, normal_id)
    anomaly_feat = _extract_features(client, anomaly_id)

    # Either max_speed or speed_std should increase
    speed_variability_changed = (
        (anomaly_feat["max_speed_mps"] or 0) > (normal_feat["max_speed_mps"] or 0) * 1.5
        or (anomaly_feat["speed_std_mps"] or 0) > (normal_feat["speed_std_mps"] or 0) * 1.5
    )
    assert speed_variability_changed, (
        f"IRREGULAR_SAMPLING did not change speed variability: "
        f"normal max_speed={normal_feat['max_speed_mps']}, std={normal_feat['speed_std_mps']}; "
        f"anomaly max_speed={anomaly_feat['max_speed_mps']}, std={anomaly_feat['speed_std_mps']}"
    )
