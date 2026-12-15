# Edu Platform

Локальная образовательная платформа для школы. Работает на сервере в локальной сети.

## Структура проекта

- `app.py` — главный файл, все маршруты (страницы и API).
- `db.py` — подключение к SQLite и создание таблиц.
- `auth.py` — авторизация, пароли, сессии.
- `materials.py` — логика для обучающих материалов.
- `tasks.py` — логика для заданий, попыток и рейтинга.
- `seed.py` — создаёт первого учителя (`teacher` / `teacher123`).
- `templates/` — HTML-шаблоны (страницы).
- `static/` — CSS-стили.
- `app.db` — база данных SQLite (создаётся автоматически).

## Запуск (разработка)

```bash
cd ~/edu
source venv/bin/activate
uvicorn app:app --host 0.0.0.0 --port 8001

Перезапуск (фон)

pkill -f "uvicorn app:app"
nohup uvicorn app:app --host 0.0.0.0 --port 8001 > uvicorn.log 2>&1 &

Бэкап базы

cp app.db backups/app-$(date +%Y%m%d).db

