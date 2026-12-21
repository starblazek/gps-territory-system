# Как запустить проект

## Что нужно
- Docker и Docker Compose
- Python 3.12+
- Node.js 18+ и npm
- Android Studio или JDK 17 (только если нужно собрать Android-приложение)

---

## 1. Настройка `.env`

Скопируй шаблон в `backend/.env`:

```bash
cd backend
cp .env.example .env
```

---

## 2. База данных (PostGIS)

Поднимаем контейнер с PostgreSQL + PostGIS:

```bash
cd backend
docker compose up -d
```

База будет доступна на `localhost:5432`.

---

## 3. Бэкенд

1. Создай и активируй виртуальное окружение:
   - Windows (PowerShell):
     ```powershell
     python -m venv .venv
     .\.venv\Scripts\Activate.ps1
     ```
   - Linux / macOS:
     ```bash
     python3 -m venv .venv
     source .venv/bin/activate
     ```

2. Установи зависимости и накати миграции:
   ```bash
   pip install -r backend/requirements.txt
   cd backend
   alembic upgrade head
   ```

3. Залей демо-данные (игроки и маршруты по Оренбургу):
   ```bash
   python scripts/seed_demo_data.py
   ```

4. Запусти сервер:
   ```bash
   uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
   ```

Swagger UI: `http://localhost:8000/docs`.

---

## 4. Обработчик событий (event_worker)

В отдельном терминале (из папки `backend/`, с тем же виртуальным окружением) запусти второе приложение, которое слушает канал `game_events` в PostgreSQL и пишет события в таблицу `game_events`:

```bash
cd backend
python -m event_worker
```

Если его не запускать, основной API продолжит работать, но новые события не появятся в ответе `GET /events`.

---

## 5. Фронтенд

В другом терминале:

```bash
cd frontend
npm install
npm run dev
```

Веб-интерфейс откроется на `http://localhost:5173`.

---

## 6. Android-приложение (опционально)

Открой папку `android/` в Android Studio или собери APK командой:

```bash
cd android
./gradlew assembleDebug
```
(в Windows — `gradlew.bat assembleDebug`). Для эмулятора локальный бэкенд доступен по адресу `10.0.2.2:8000`.

---

## 7. Тесты

Создай отдельную тестовую базу `territory_test` и запусти `pytest`:

```bash
docker exec -it territory_postgis psql -U postgres -c "CREATE DATABASE territory_test;"
docker exec -it territory_postgis psql -U postgres -d territory_test -c "CREATE EXTENSION IF NOT EXISTS postgis;"
```

PowerShell:
```powershell
$env:TEST_DATABASE_URL = "postgresql+psycopg://postgres:postgres@localhost:5432/territory_test"
pytest backend/tests
```
