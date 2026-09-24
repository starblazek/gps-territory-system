# Territory System - Backend (Этап 1)

Бэкенд системы геймифицированного управления виртуальными территориями на основе анализа пространственно-временных данных.

## Стек технологий Этапа 1

- **Python 3.14**
- **FastAPI** — веб-фреймворк и REST API
- **SQLAlchemy 2.0** — ORM для взаимодействия с базой данных
- **PostgreSQL 16 + PostGIS 3.4** — реляционная СУБД с поддержкой пространственных данных
- **GeoAlchemy2** — интеграция геометрий PostGIS с SQLAlchemy
- **Pydantic v2** — валидация схем данных
- **Alembic** — управление миграциями базы данных
- **Docker Compose** — локальное развёртывание СУБД

## Структура проекта

```text
backend/
├── alembic/              # Конфигурация и скрипты миграций
├── app/
│   ├── models/           # SQLAlchemy модели (User, Track, TrackPoint)
│   ├── routers/          # API эндпоинты
│   ├── schemas/          # Pydantic схемы
│   ├── services/         # Бизнес-логика (работа с треками и точками)
│   ├── database.py       # Подключение к БД и сессии
│   └── main.py           # Точка входа FastAPI
├── .env                  # Переменные окружения
├── .env.example          # Пример переменных окружения
├── .gitignore
├── alembic.ini           # Конфигурация Alembic
├── docker-compose.yml    # Контейнер PostgreSQL + PostGIS
├── requirements.txt      # Зависимости Python
└── README.md
```

## Запуск проекта

1. **Запуск базы данных PostGIS**:
   ```bash
   docker compose up -d
   ```

2. **Применение миграций**:
   ```bash
   alembic upgrade head
   ```

3. **Запуск сервера**:
   ```bash
   uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
   ```

## Документация API

- Swagger UI: [http://localhost:8000/docs](http://localhost:8000/docs)
- Health check: [http://localhost:8000/health](http://localhost:8000/health)
