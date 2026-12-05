# Архитектура проекта

Коротко о том, как устроен проект и какая база используется.

## Из чего всё состоит

Система состоит из трёх основных частей:

1. **Веб-клиент (`frontend/`)** — интерфейс на React + TypeScript + Vite с картой на Leaflet. Общается с сервером по HTTP/JSON, авторизация через Bearer JWT-токен. Включает карту, дашборд, лидерборд, ленту событий и профиль.
2. **Android-клиент (`android/`)** — мобильное приложение на Kotlin + Jetpack Compose. Снимает GPS-координаты, сохраняет их локально в базу Room и отправляет на сервер пачками через Retrofit (заголовок `X-User`).
3. **Бэкенд (`backend/`)** — сервер на FastAPI (Python) и база данных PostgreSQL 16 + PostGIS 3.4:
   - `app/routers/` — роутеры API (авторизация, треки, территории, GeoJSON, события, статистика);
   - `app/services/` — подсчёт дистанции, проверка замкнутости трека и захват территорий через PostGIS;
   - `app/models/` — модели SQLAlchemy + GeoAlchemy2.

---

## База данных

Координаты хранятся в WGS-84 (`EPSG:4326`), а расстояния и площади считаются в метрах через приведение геометрии к `geography`.

### Таблицы и связи

- **`users`** (`id`, `username`, `hashed_password`, `email`, `display_name`, `created_at`)
  - Пользователи системы. `username` и `email` уникальны.
  - Один пользователь может записывать много треков (`tracks`), владеть множеством территорий (`virtual_territories`) и совершать игровые события (`game_events`).

- **`tracks`** (`id`, `user_id -> users.id`, `started_at`, `finished_at`, `sport_type`, `geometry`)
  - Записанные маршруты. `geometry` имеет тип `LINESTRING (4326)` и строится после завершения трека.
  - Состоит из множества точек (`track_points`) и может сформировать максимум одну территорию (`virtual_territories`, связь 1:1).

- **`track_points`** (`id`, `track_id -> tracks.id`, `client_point_id`, `timestamp`, `location`, `accuracy`, `speed`)
  - Отдельные GPS-точки маршрута (`location` — `POINT (4326)`).
  - Стоит уникальное ограничение на пару `(track_id, client_point_id)`, чтобы при повторной отправке точек с телефона не появлялись дубли.

- **`virtual_territories`** (`id`, `owner_id -> users.id`, `track_id -> tracks.id`, `area_m2`, `geometry`, `created_at`)
  - Захваченные зоны (`geometry` — `MULTIPOLYGON (4326)`, `area_m2` — площадь в м²).
  - Поле `track_id` уникально: один завершённый трек даёт не больше одной территории.
  - Территория создаётся, если в треке от 4 точек и расстояние между стартом и финишем не больше `50.0` м. Пересечения с чужими зонами вырезаются через `ST_Difference`, а оставшиеся куски меньше `50.0` м² удаляются.

- **`game_events`** (`id`, `user_id -> users.id`, `event_type`, `target_user_id -> users.id`, `territory_id`, `track_id`, `area_m2`, `title`, `details`, `created_at`)
  - Лента игровых событий (создание, захват, урезание или потеря территории, завершение трека).
