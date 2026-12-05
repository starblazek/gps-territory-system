# Архитектура проекта

Коротко о том, как устроен проект и какая база используется.

## Из чего всё состоит

```mermaid
flowchart LR
    Web["Веб-клиент (React + Leaflet)"] -->|"HTTP/JSON + JWT"| API["Бэкенд (FastAPI)"]
    Android["Android-клиент (Kotlin + Room)"] -->|"Retrofit + X-User"| API
    API --> DB["PostgreSQL + PostGIS (EPSG:4326)"]
```

- **`backend/`** — сервер на FastAPI (Python):
  - `app/routers/` — роутеры API (авторизация, треки, территории, GeoJSON, события, статистика);
  - `app/services/` — логика подсчета дистанции, проверки замкнутости трека и захвата территорий через PostGIS;
  - `app/models/` — модели SQLAlchemy + GeoAlchemy2.
- **`frontend/`** — веб-интерфейс на React + Vite с картой Leaflet, дашбордом, лидербордом и лентой событий.
- **`android/`** — мобильное приложение на Kotlin + Jetpack Compose. Снимает GPS-координаты, сохраняет их локально в Room и отправляет на сервер пачками.

---

## Схема базы данных

Координаты хранятся в WGS-84 (`EPSG:4326`), расстояния и площади считаются в метрах через `geography`.

```mermaid
erDiagram
    users ||--o{ tracks : "пишет"
    users ||--o{ virtual_territories : "владеет"
    users ||--o{ game_events : "совершает"
    tracks ||--o{ track_points : "содержит"
    tracks ||--o| virtual_territories : "дает зону"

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
        geometry geometry "LINESTRING 4326"
    }

    track_points {
        int id PK
        int track_id FK
        string client_point_id
        datetime timestamp
        geometry location "POINT 4326"
        float accuracy
        float speed
    }

    virtual_territories {
        int id PK
        int owner_id FK
        int track_id FK "unique"
        float area_m2
        geometry geometry "MULTIPOLYGON 4326"
        datetime created_at
    }

    game_events {
        int id PK
        int user_id FK
        string event_type
        int target_user_id FK "nullable"
        int territory_id
        int track_id
        float area_m2
        string title
        string details
        datetime created_at
    }
```


