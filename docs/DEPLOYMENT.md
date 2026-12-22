# Как запустить проект

## Что нужно
- Docker и Docker Compose
- Python 3.12+
- Node.js 18+ и npm
- Android Studio или JDK 17 (только если нужно собрать Android-приложение)

---

## 1. База данных (PostGIS) и HashiCorp Vault

Поднимаем контейнеры PostgreSQL + PostGIS и HashiCorp Vault:

```bash
cd backend
docker compose up -d
```

- База будет доступна на `localhost:5432`.
- HashiCorp Vault (веб-интерфейс и API) будет доступен на `http://localhost:8200`.

---

## 2. Настройка Vault и `.env`

Один раз запусти скрипт настройки (из папки `backend/`, с активированным `.venv`):

```powershell
cd backend
python scripts/init_vault.py
```

Что делает скрипт:
1. При первом запуске инициализирует Vault и сохраняет ключ разблокировки и `root_token` в `backend/vault/init-keys.json` (этот файл в `.gitignore`).
2. Разблокирует Vault (unseal).
3. Включает хранилище `secret/` и записывает туда логин, пароль и адрес БД по пути `secret/data/gps-system/database`.
4. Создаёт политику `gps-backend-read` (`backend/vault/policies/gps-backend-read.hcl`) с доступом только на чтение и AppRole `gps-backend`.
5. Записывает в `backend/.env` только данные для входа в Vault (`VAULT_ADDR`, `VAULT_MOUNT_POINT`, `VAULT_SECRET_PATH`, `VAULT_ROLE_ID`, `VAULT_SECRET_ID`). Паролей БД и `root_token` там нет.

После перезапуска контейнера `territory_vault` хранилище снова закрывается (переходит в состояние `sealed`). Чтобы открыть его обратно (данные при этом не теряются, они лежат в volume `vault_data`):

```powershell
python scripts/init_vault.py --unseal-only
```

Дополнительные флаги `init_vault.py`:
- `--update-secrets` - перезаписать данные БД в Vault (работает вместе с `--db-password`, `--db-user`, `--db-name`, `--db-host`, `--db-port`, `--db-url`);
- `--rotate-secret-id` - перевыпустить `VAULT_SECRET_ID` и обновить `backend/.env`.

Чтобы посмотреть секреты в браузере, можно зайти на `http://localhost:8200/ui` (токен для входа лежит в `backend/vault/init-keys.json`). Если Vault остановлен или закрыт, бэкенд просто не запустится и выведет ошибку. Если поменять пароль в Vault и перезапустить сервер, он подтянет новое значение.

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
