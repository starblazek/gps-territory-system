# Архитектура проекта

Коротко о том, как устроен проект, какая база данных используется и как проходит захват территории.

## Из чего всё состоит

Система состоит из пяти основных частей:

1. **Веб-клиент (`frontend/`)** - интерфейс на React + TypeScript + Vite с картой на Leaflet. Общается с сервером по HTTP/JSON, авторизация через Bearer JWT-токен. Включает карту, дашборд, лидерборд, ленту событий и профиль.
2. **Android-клиент (`android/`)** - мобильное приложение на Kotlin + Jetpack Compose. Снимает GPS-координаты, сохраняет их локально в базу Room и отправляет на сервер пачками через Retrofit (заголовок `X-User`).
3. **Бэкенд (`backend/app/`)** - сервер на FastAPI (Python) и база данных PostgreSQL 16 + PostGIS 3.4:
   - `app/routers/` - роутеры API (авторизация, треки, территории, GeoJSON, события, статистика);
   - `app/services/` - подсчёт дистанции, проверка замкнутости трека и захват территорий через PostGIS;
   - `app/events/` - отправка уведомлений о событиях в PostgreSQL через `pg_notify`;
   - `app/vault_client.py` - получение настроек подключения к БД из HashiCorp Vault при запуске;
   - `app/models/` - модели SQLAlchemy + GeoAlchemy2.
4. **Обработчик событий (`backend/event_worker/`)** - отдельное Python-приложение для асинхронной работы с игровыми событиями. Оно слушает канал `game_events` в PostgreSQL, проверяет пришедший JSON и сохраняет записи в таблицу `game_events`.
5. **Хранилище секретов (HashiCorp Vault)** - отдельный контейнер из `backend/docker-compose.yml`. В нём лежат логин, пароль и строка подключения к БД (`secret/data/gps-system/database`). При запуске бэкенд, миграции Alembic и `event_worker` заходят в Vault по AppRole с правами только на чтение, забирают нужные данные и сразу отзывают временный токен.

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
    participant Client as Клиент
    participant API as Бэкенд
    participant DB as PostGIS
    participant Worker as event_worker

    Client->>API: POST /tracks/id/territory
    API->>DB: Проверка трека и замкнутости
    alt Трек не замкнут или меньше 4 точек
        DB-->>API: Ошибка проверки
        API-->>Client: HTTP 422
    else Трек подходит
        API->>DB: Построение полигона MultiPolygon
        API->>DB: Поиск пересечений с чужими зонами
        API->>DB: Вырезание пересечений ST_Difference
        API->>DB: Сохранение зоны и pg_notify('game_events', ...)
        DB-->>API: Коммит транзакции
        API-->>Client: HTTP 201 Created
        DB-->>Worker: Уведомление из канала game_events
        Worker->>DB: Запись события в game_events
    end
```

---

## Асинхронные события (PostgreSQL LISTEN/NOTIFY)

Чтобы основной сервер не занимался записью ленты событий прямо во время запроса, добавлен второй процесс: `backend/event_worker`.

Как это работает:
- При завершении трека (`POST /tracks/{track_id}/finish`) и создании территории (`POST /tracks/{track_id}/territory`) бэкенд вызывает `notify_game_event()` и выполняет `SELECT pg_notify('game_events', json)`.
- PostgreSQL отправляет уведомление только после успешного `commit()`. Если транзакция откатывается, уведомление не уходит.
- Отдельное приложение `event_worker` держит подключение к базе с командой `LISTEN game_events`. Как только приходит сообщение, оно проверяет данные по схеме `GameEventPayload` и сохраняет запись в таблицу `game_events`.
- Типы событий: `track_completed`, `territory_created`, `territory_trimmed`, `territory_lost`.
- Если соединение с БД обрывается, воркер сам пытается переподключиться с растущей паузой (от 1 до 30 секунд). При остановке по `Ctrl+C` завершает работу аккуратно.
- Есть ограничение: у `NOTIFY` нет очереди, поэтому если воркер выключен во время запроса, эти уведомления не сохранятся. Также при запуске нескольких копий воркера одно событие может записаться несколько раз.
