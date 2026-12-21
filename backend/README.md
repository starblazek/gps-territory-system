# Territory System — Backend

Серверная часть информационной системы геймифицированного управления виртуальными территориями на основе анализа пространственно-временных данных.

## 🛠 Стек технологий

- **Python 3.14**
- **FastAPI 0.115+** — REST API с автоматической валидацией и OpenAPI документацией
- **SQLAlchemy 2.0** — современный ORM синтаксис
- **PostgreSQL 16 + PostGIS 3.4** — пространственная база данных с поддержкой геодезических типов WGS-84
- **GeoAlchemy2** — интеграция пространственных типов PostGIS с SQLAlchemy
- **Alembic** — версионирование и миграции схемы БД
- **PyJWT** — токены доступа стандарта JWT (HS256)
- **Docker Compose** — контейнеризация базы данных PostGIS
- **pytest** — автоматизированный тестовый набор (113 тестов)

## Структура проекта

```text
backend/
├── alembic/              # Миграции схемы БД
│   └── versions/         # Скрипты ревизий (Users, Tracks, Points, Territories, Events)
├── app/
│   ├── events/           # Отправка уведомлений в PostgreSQL (pg_notify)
│   ├── models/           # SQLAlchemy модели (User, Track, TrackPoint, VirtualTerritory, GameEvent)
│   ├── routers/          # API контроллеры:
│   │   ├── auth.py       # Регистрация, логин, demo-login, профиль
│   │   ├── tracks.py     # Треки, точки, пакетная вставка, расчет сегментов, симуляция
│   │   ├── territories.py# Формирование территорий и механика захвата
│   │   ├── territory_analysis.py # Пространственный анализ пересечений
│   │   ├── territory_list.py     # Получение списка территорий
│   │   ├── geojson.py    # GeoJSON FeatureCollection для карты
│   │   ├── events.py     # Хронологическая лента игровых событий
│   │   └── stats.py      # Дашборд, лидерборд, статистика достижений
│   ├── schemas/          # Pydantic схемы валидации запросов и ответов
│   ├── services/         # Бизнес-логика и пространственные алгоритмы:
│   │   ├── security.py   # Хэширование PBKDF2 и JWT токены
│   │   ├── track_service.py      # Обработка GPS точек и вычисление LineString
│   │   ├── territory_service.py  # Построение MultiPolygon, ST_Difference захват
│   │   ├── territory_analysis.py # ST_Intersection, ST_Area
│   │   ├── simulation_service.py # Симуляция спортивных маршрутов в Оренбурге
│   │   └── stats_service.py      # Расчет лидерборда, дашборда и ачивок
│   ├── database.py       # Подключение к БД и сессии
│   ├── dependencies.py   # JWT авторизация + fallback на X-User для тестов
│   └── main.py           # Точка входа приложения
├── event_worker/         # Отдельное приложение: слушает LISTEN game_events и пишет в БД
│   ├── __init__.py
│   ├── __main__.py
│   └── main.py
├── scripts/
│   └── seed_demo_data.py # Заполнение демонстрационными данными
├── tests/                # 113 тестов pytest
├── docker-compose.yml    # Контейнер PostGIS
├── requirements.txt      # Зависимости Python
└── alembic.ini           # Конфигурация миграций
```

## Запуск и тестирование

1. **Запуск базы данных**:
   ```bash
   docker compose up -d
   ```

2. **Применение миграций**:
   ```bash
   alembic upgrade head
   ```

3. **Генерация демонстрационных данных**:
   ```bash
   python scripts/seed_demo_data.py
   ```

4. **Запуск API сервера**:
   ```bash
   uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
   ```

5. **Запуск обработчика событий** (в отдельном терминале из `backend/`):
   ```bash
   python -m event_worker
   ```
   Он принимает уведомления из канала `game_events` в PostgreSQL и сохраняет их в таблицу `game_events`.

6. **Запуск тестов**:
   ```bash
   $env:TEST_DATABASE_URL = "postgresql+psycopg://postgres:postgres@localhost:5432/territory_test"
   pytest tests/
   ```

## Документация API

- Swagger UI: [http://localhost:8000/docs](http://localhost:8000/docs)
- ReDoc: [http://localhost:8000/redoc](http://localhost:8000/redoc)
- Health check: [http://localhost:8000/health](http://localhost:8000/health)
