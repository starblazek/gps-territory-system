# Territory System - Backend

Серверная часть проекта для работы с GPS-треками и виртуальными территориями на карте.

## Стек

- **Python 3.12+**
- **FastAPI 0.115+** - REST API и документация Swagger
- **SQLAlchemy 2.0** - работа с БД через ORM
- **PostgreSQL 16 + PostGIS 3.4** - база данных с поддержкой геометрии (WGS-84)
- **GeoAlchemy2** - типы PostGIS для SQLAlchemy
- **Alembic** - миграции базы данных
- **HashiCorp Vault + hvac** - хранение пароля и строки подключения к БД
- **Docker Compose** - запуск PostGIS и Vault
- **pytest** - автотесты

## Структура проекта

```text
backend/
├── alembic/              # Миграции схемы БД
│   └── versions/         # Скрипты ревизий (users, tracks, track_points, virtual_territories, game_events)
├── app/
│   ├── events/           # Отправка уведомлений в PostgreSQL (pg_notify)
│   ├── models/           # Модели SQLAlchemy
│   ├── routers/          # Эндпоинты API (tracks, territories, analysis, list, geojson, events)
│   ├── schemas/          # Схемы Pydantic
│   ├── services/         # Бизнес-логика (треки, территории, анализ, фичи, датасет)
│   ├── database.py       # Настройка подключения к БД (URL берётся из Vault)
│   ├── dependencies.py   # Зависимости FastAPI
│   ├── vault_client.py   # Получение секретов из HashiCorp Vault через AppRole
│   └── main.py           # Точка входа приложения
├── event_worker/         # Отдельное приложение: слушает LISTEN game_events и пишет в БД
│   ├── __init__.py
│   ├── __main__.py
│   └── main.py
├── scripts/
│   ├── init_vault.py     # Первичная настройка и разблокировка Vault
│   └── verify_stage1.py  # Проверка базового API и PostGIS
├── vault/
│   ├── config/           # Конфиг Vault (vault.hcl)
│   └── policies/         # Политика только на чтение секретов БД
├── tests/                # Тесты pytest
├── docker-compose.yml    # Контейнеры PostGIS и Vault
├── requirements.txt      # Зависимости Python
└── alembic.ini           # Конфигурация миграций
```

## Запуск и тестирование

1. **Запуск базы данных и Vault**:
   ```bash
   docker compose up -d
   ```

2. **Настройка Vault и `.env`** (один раз; после перезапуска контейнера Vault нужно выполнить с `--unseal-only`):
   ```bash
   python scripts/init_vault.py
   ```
   В `backend/.env` хранятся только параметры доступа к Vault (`VAULT_ADDR`, `VAULT_ROLE_ID`, `VAULT_SECRET_ID` и путь к секрету), сам пароль от БД лежит в Vault. Подробнее про это написано в `docs/DEPLOYMENT.md`.

3. **Применение миграций**:
   ```bash
   alembic upgrade head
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
   Для тестов используется отдельная переменная `TEST_DATABASE_URL`, чтобы не трогать рабочую базу и Vault.

## Документация API

- Swagger UI: [http://localhost:8000/docs](http://localhost:8000/docs)
- ReDoc: [http://localhost:8000/redoc](http://localhost:8000/redoc)
- Health check: [http://localhost:8000/health](http://localhost:8000/health)
