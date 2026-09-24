import sys
from pathlib import Path
from datetime import datetime, timezone, timedelta

# Ensure backend root is in sys.path
backend_dir = Path(__file__).resolve().parent.parent
if str(backend_dir) not in sys.path:
    sys.path.insert(0, str(backend_dir))

from fastapi.testclient import TestClient
from sqlalchemy import text
from app.main import app
from app.database import SessionLocal

client = TestClient(app)


def verify_stage1() -> None:
    print("=" * 60)
    print("ВЕРИФИКАЦИЯ ЭТАПА 1")
    print("=" * 60)

    # 1. Health check
    print("\n[1] Проверка GET /health:")
    health_res = client.get("/health")
    assert health_res.status_code == 200, f"Health check failed: {health_res.text}"
    print(f"    Статус: {health_res.status_code} OK -> {health_res.json()}")

    # 2. Создание трека
    print("\n[2] Проверка POST /tracks:")
    track_res = client.post("/tracks", json={"sport_type": "running"})
    assert track_res.status_code == 201, f"Track creation failed: {track_res.text}"
    track_data = track_res.json()
    track_id = track_data["id"]
    print(f"    Трек успешно создан: id={track_id}, sport_type={track_data['sport_type']}, status={track_data['status']}")

    # 3. Отправка синтетических GPS-точек
    print(f"\n[3] Отправка 15 синтетических GPS-точек для track_id={track_id}:")
    base_lat = 51.7681
    base_lon = 55.0972
    base_time = datetime(2026, 9, 25, 7, 0, 0, tzinfo=timezone.utc)

    for i in range(15):
        lat = round(base_lat + i * 0.0002, 6)
        lon = round(base_lon + i * 0.0003, 6)
        point_payload = {
            "latitude": lat,
            "longitude": lon,
            "timestamp": (base_time + timedelta(seconds=i * 5)).isoformat(),
            "accuracy": round(5.0 + (i % 3) * 0.5, 1),
            "speed": round(2.8 + (i % 4) * 0.2, 1),
        }
        res = client.post(f"/tracks/{track_id}/points", json=point_payload)
        assert res.status_code == 201, f"Failed to add point {i}: {res.text}"
        data = res.json()
        print(f"    Точка {i+1:02d}: ID={data['id']}, lat={data['latitude']}, lon={data['longitude']}, speed={data['speed']}")

    # 4. Проверка через прямой SQL запрос в PostgreSQL + PostGIS
    print("\n[4] Прямая проверка в PostgreSQL + PostGIS (ST_AsText, ST_SRID, ST_X, ST_Y):")
    with SessionLocal() as db:
        # Проверяем версию PostGIS
        version_result = db.execute(text("SELECT PostGIS_Version();")).scalar()
        print(f"    PostGIS Version: {version_result}")

        # Проверяем точки данного трека
        query = text("""
            SELECT 
                id, 
                track_id, 
                ST_AsText(location) AS wkt, 
                ST_SRID(location) AS srid,
                ST_X(location) AS lon, 
                ST_Y(location) AS lat
            FROM track_points
            WHERE track_id = :track_id
            ORDER BY id ASC;
        """)
        rows = db.execute(query, {"track_id": track_id}).mappings().all()
        print(f"    Найдено {len(rows)} точек в БД для трека {track_id}:")
        for row in rows:
            print(f"      id={row['id']} | SRID={row['srid']} | WKT={row['wkt']} | Lon={row['lon']} | Lat={row['lat']}")

            # Важнейшие проверки
            assert row['srid'] == 4326, f"SRID must be 4326, got {row['srid']}"
            assert row['wkt'].startswith("POINT("), f"Geometry must be POINT, got {row['wkt']}"

    print("\n" + "=" * 60)
    print("ВСЕ ПРОВЕРКИ ЭТАПА 1 УСПЕШНО ПРОЙДЕНЫ!")
    print("=" * 60)


if __name__ == "__main__":
    verify_stage1()
