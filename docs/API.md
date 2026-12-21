# Эндпоинты API

Полная документация Swagger открывается на `http://localhost:8000/docs` после запуска бэкенда.
Для авторизации передается заголовок `Authorization: Bearer <token>` (или `X-User` в тестах и на Android).

## Авторизация и статус
- `GET /health` — проверка работы сервера
- `POST /auth/register` — регистрация
- `POST /auth/login` — вход
- `POST /auth/demo-login/{username}` — быстрый демо-вход
- `GET /auth/me` — текущий пользователь
- `GET /auth/users` — список пользователей

## Треки
- `GET /tracks` — список треков
- `POST /tracks` — создать трек
- `POST /tracks/{track_id}/points` — добавить одну точку
- `POST /tracks/{track_id}/points/batch` — добавить пачку точек
- `POST /tracks/{track_id}/finish` — завершить трек
- `GET /tracks/{track_id}/summary` — сводка (дистанция, время, скорость)
- `GET /tracks/{track_id}/segments` — сегменты маршрута
- `GET /tracks/{track_id}/validation` — проверка на ошибки GPS
- `GET /tracks/{track_id}/features` — признаки трека
- `GET /tracks/presets/list` — пресеты симулятора
- `POST /tracks/simulate` — запустить симуляцию маршрута
- `POST /tracks/upload` — загрузить трек из файла

## Территории и карта
- `POST /tracks/{track_id}/territory` — создать территорию из трека (с захватом пересечений)
- `GET /territories` — список территорий
- `GET /territories/{territory_id}/details` — детали территории
- `GET /territories/{id_a}/intersection/{id_b}` — анализ пересечения двух зон
- `GET /geojson/tracks` — треки в формате GeoJSON
- `GET /geojson/territories` — территории в формате GeoJSON

## События и статистика
- `GET /events` - лента событий (заполняется отдельно через `event_worker` по уведомлениям PostgreSQL `LISTEN/NOTIFY`; есть параметры `mine_only`, `event_type`, `limit`)
- `GET /stats/dashboard` - данные для дашборда
- `GET /stats/leaderboard` - таблица лидеров
- `GET /stats/user` - статистика и ачивки пользователя
