# Архитектура проекта

Коротко о том, как устроен проект, какая база данных используется и как проходит захват территории.

## Из чего всё состоит

Система состоит из трёх основных частей:

1. **Веб-клиент (`frontend/`)** — интерфейс на React + TypeScript + Vite с картой на Leaflet. Общается с сервером по HTTP/JSON, авторизация через Bearer JWT-токен. Включает карту, дашборд, лидерборд, ленту событий и профиль.
2. **Android-клиент (`android/`)** — мобильное приложение на Kotlin + Jetpack Compose. Снимает GPS-координаты, сохраняет их локально в базу Room и отправляет на сервер пачками через Retrofit (заголовок `X-User`).
3. **Бэкенд (`backend/`)** — сервер на FastAPI (Python) и база данных PostgreSQL 16 + PostGIS 3.4:
   - `app/routers/` — роутеры API (авторизация, треки, территории, GeoJSON, события, статистика);
   - `app/services/` — подсчёт дистанции, проверка замкнутости трека и захват территорий через PostGIS;
   - `app/models/` — модели SQLAlchemy + GeoAlchemy2.

---

## Схема базы данных

Координаты хранятся в WGS-84 (`EPSG:4326`), а расстояния и площади считаются в метрах через приведение геометрии к `geography`.

```mermaid
erDiagram
    users ||--o{ tracks : writes
    users ||--o{ virtual_territories : owns
    users ||--o{ game_events : triggers
    tracks ||--o{ track_points : contains
    tracks ||--o| virtual_territories : forms

    users {
        int id PK
        string username UK
        string hashed_password
        string email UK
        string display_name
        datetime created_at
    }

    tracks {
        int id PK
        int user_id FK
        datetime started_at
        datetime finished_at
        string sport_type
        geometry geometry
    }

    track_points {
        int id PK
        int track_id FK
        string client_point_id
        datetime timestamp
        geometry location
        float accuracy
        float speed
    }

    virtual_territories {
        int id PK
        int owner_id FK
        int track_id FK
        float area_m2
        geometry geometry
        datetime created_at
    }

    game_events {
        int id PK
        int user_id FK
        string event_type
        int target_user_id FK
        int territory_id
        int track_id
        float area_m2
        string title
        string details
        datetime created_at
    }
```

- В `track_points` стоит уникальное ограничение на пару `(track_id, client_point_id)`, чтобы при повторной отправке точек с телефона не появлялись дубли.
- В `virtual_territories` поле `track_id` уникально: один завершённый трек даёт не больше одной территории (`geometry` — `MULTIPOLYGON`, `tracks.geometry` — `LINESTRING`, `track_points.location` — `POINT`).

---

## Диаграмма последовательности: захват территории

При вызове `POST /tracks/{track_id}/territory` сервер в одной транзакции проверяет замкнутость маршрута (минимум 4 точки и расстояние между стартом и финишем не больше `50.0` м), строит полигон и вырезает пересекающиеся куски чужих зон через `ST_Difference` (осколки меньше `50.0` м² удаляются).

```mermaid
sequenceDiagram
    actor User as Пользователь
    participant API as FastAPI Router
    participant Service as TerritoryService
    participant DB as PostgreSQL PostGIS

    User->>API: POST /tracks/id/territory
    API->>Service: create_territory_from_track
    Service->>DB: SELECT track FOR UPDATE
    Service->>DB: Проверка точек >= 4 и ST_Distance <= 50 м
    alt Трек не замкнут или мало точек
        Service-->>API: HTTP 422
        API-->>User: Ошибка валидации
    else Трек валиден
        Service->>DB: Построение MultiPolygon и pg_advisory_xact_lock
        Service->>DB: Поиск пересечений ST_Intersects FOR UPDATE
        loop Для каждой пересечённой зоны
            Service->>DB: ST_Difference и пересчёт ST_Area
            alt Остаток меньше 50 м2
                Service->>DB: DELETE FROM virtual_territories
            else Остаток от 50 м2
                Service->>DB: UPDATE virtual_territories
            end
            Service->>DB: INSERT INTO game_events
        end
        Service->>DB: INSERT новой зоны и события territory_created
        Service->>DB: COMMIT
        Service-->>API: TerritoryResponse
        API-->>User: HTTP 201 Created
    end
```
