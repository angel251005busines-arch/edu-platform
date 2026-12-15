"""
Главный файл. Здесь все страницы и API.
Запуск: uvicorn app:app --host 0.0.0.0 --port 8000
"""
from pathlib import Path


import logging
import sqlite3

from fastapi import FastAPI, Request, Form, Body, HTTPException, UploadFile, File
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.exceptions import HTTPException as StarletteHTTPException


from tasks import (
    list_tasks, get_task, create_task, create_attempt,
    get_attempt_by_token, finish_attempt, get_student_rating, get_all_ratings,
)


from db import init_db, get_db
from auth import (
    verify_password, create_session, delete_session,
    get_current_user, require_user, require_teacher, SESSION_COOKIE,
)
from materials import (
    list_materials, get_material, create_material, delete_material,
)


app = FastAPI(title="Edu Platform")
logger = logging.getLogger("edu")

# Шаблоны и статика
BASE_DIR = Path(__file__).parent
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(request: Request, exc: StarletteHTTPException):
    """Для HTML-страниц — понятная страница/редирект вместо сырого JSON с detail."""
    if "text/html" in request.headers.get("accept", ""):
        if exc.status_code == 401:
            return RedirectResponse("/login", status_code=303)
        return templates.TemplateResponse(
            "error.html",
            {
                "request": request,
                "user": get_current_user(request),
                "status_code": exc.status_code,
                "detail": exc.detail,
            },
            status_code=exc.status_code,
        )
    return JSONResponse({"detail": exc.detail}, status_code=exc.status_code)


@app.on_event("startup")
def startup():
    """При старте создаём таблицы, если их нет."""
    init_db()


# ---------- Страницы ----------

@app.get("/", response_class=HTMLResponse)
def home(request: Request):
    user = get_current_user(request)
    if not user:
        return RedirectResponse("/login", status_code=303)
    return templates.TemplateResponse("home.html", {"request": request, "user": user})



@app.get("/login", response_class=HTMLResponse)
def login_page(request: Request, registered: int = 0):
    if get_current_user(request):
        return RedirectResponse("/", status_code=303)
    return templates.TemplateResponse(
        "login.html",
        {"request": request, "error": None, "registered": bool(registered)},
    )


@app.post("/login")
def login_submit(
    request: Request,
    login: str = Form(...),
    password: str = Form(...),
):
    conn = get_db()
    row = conn.execute(
        "SELECT id, password_hash FROM users WHERE login = ?", (login,)
    ).fetchone()
    conn.close()

    if not row or not verify_password(password, row["password_hash"]):
        return templates.TemplateResponse(
            "login.html",
            {"request": request, "error": "Неверный логин или пароль"},
            status_code=401,
        )

    token = create_session(row["id"])
    response = RedirectResponse("/", status_code=303)
    response.set_cookie(
        SESSION_COOKIE, token,
        httponly=True,   # JS не может прочитать cookie — защита от XSS
        samesite="lax",
        max_age=7 * 24 * 3600,
    )
    return response


@app.get("/logout")
def logout(request: Request):
    token = request.cookies.get(SESSION_COOKIE)
    if token:
        delete_session(token)
    response = RedirectResponse("/login", status_code=303)
    response.delete_cookie(SESSION_COOKIE)
    return response


@app.get("/health")
def health():
    return {"status": "ok"}

# ---------- Материалы ----------

MAX_HTML_SIZE = 2 * 1024 * 1024  # 2 МБ


@app.get("/materials", response_class=HTMLResponse)
def materials_list(request: Request):
    user = require_user(request)
    items = list_materials()
    return templates.TemplateResponse(
        "materials.html",
        {"request": request, "user": user, "items": items},
    )


@app.get("/materials/{material_id}", response_class=HTMLResponse)
def material_view(request: Request, material_id: int):
    user = require_user(request)
    material = get_material(material_id)
    if not material:
        raise HTTPException(status_code=404, detail="Материал не найден")
    return templates.TemplateResponse(
        "material_view.html",
        {"request": request, "user": user, "material": material},
    )


@app.get("/teacher/materials/upload", response_class=HTMLResponse)
def material_upload_page(request: Request):
    user = require_teacher(request)
    return templates.TemplateResponse(
        "material_upload.html",
        {"request": request, "user": user, "error": None},
    )


@app.post("/teacher/materials/upload")
async def material_upload_submit(
    request: Request,
    title: str = Form(...),
    file: UploadFile = File(...),
):
    user = require_teacher(request)

    if not file.filename.lower().endswith((".html", ".htm")):
        return templates.TemplateResponse(
            "material_upload.html",
            {"request": request, "user": user,
             "error": "Файл должен быть .html или .htm"},
            status_code=400,
        )

    content = await file.read()
    if len(content) > MAX_HTML_SIZE:
        return templates.TemplateResponse(
            "material_upload.html",
            {"request": request, "user": user,
             "error": f"Файл больше {MAX_HTML_SIZE // 1024 // 1024} МБ"},
            status_code=400,
        )

    try:
        html_text = content.decode("utf-8")
    except UnicodeDecodeError:
        return templates.TemplateResponse(
            "material_upload.html",
            {"request": request, "user": user,
             "error": "Файл должен быть в кодировке UTF-8"},
            status_code=400,
        )

    create_material(title, html_text, user["id"])
    return RedirectResponse("/materials", status_code=303)


@app.post("/teacher/materials/{material_id}/delete")
def material_delete(request: Request, material_id: int):
    user = require_teacher(request)
    delete_material(material_id)
    return RedirectResponse("/materials", status_code=303)

# ---------- Задания ----------

@app.get("/tasks", response_class=HTMLResponse)
def tasks_list(request: Request):
    user = require_user(request)
    items = list_tasks()
    return templates.TemplateResponse(
        "tasks.html",
        {"request": request, "user": user, "items": items},
    )

@app.get("/teacher/tasks/upload", response_class=HTMLResponse)
def task_upload_page(request: Request):
    user = require_teacher(request)
    return templates.TemplateResponse(
        "task_upload.html",
        {"request": request, "user": user, "error": None},
    )

@app.post("/teacher/tasks/upload")
async def task_upload_submit(
    request: Request,
    title: str = Form(...),
    max_score: int = Form(...),
    file: UploadFile = File(...),
):

    user = require_teacher(request)

    if not 1 <= max_score <= 100:
        return templates.TemplateResponse(
            "task_upload.html",
            {"request": request, "user": user, "error": "Максимальный балл должен быть от 1 до 100"},
            status_code=400,
        )

    if not file.filename.lower().endswith((".html", ".htm")):
        return templates.TemplateResponse(
            "task_upload.html",
            {"request": request, "user": user, "error": "Файл должен быть .html или .htm"},
            status_code=400,
        )

    content = await file.read()
    if len(content) > MAX_HTML_SIZE:
        return templates.TemplateResponse(
            "task_upload.html",
            {"request": request, "user": user, "error": f"Файл больше {MAX_HTML_SIZE // 1024 // 1024} МБ"},
            status_code=400,
        )

    try:
        html_text = content.decode("utf-8")
    except UnicodeDecodeError:
        return templates.TemplateResponse(
            "task_upload.html",
            {"request": request, "user": user, "error": "Файл должен быть в кодировке UTF-8"},
            status_code=400,
        )

    create_task(title, html_text, max_score, user["id"])
    return RedirectResponse("/tasks", status_code=303)


@app.get("/tasks/{task_id}/start")
def task_start(request: Request, task_id: int):
    """Создаёт попытку и редиректит на прохождение."""
    user = require_user(request)
    task = get_task(task_id)
    if not task:
        raise HTTPException(status_code=404, detail="Задание не найдено")
    
    attempt = create_attempt(user["id"], task_id)
    return RedirectResponse(f"/attempts/{attempt['token']}", status_code=303)


@app.get("/attempts/{token}", response_class=HTMLResponse)
def attempt_view(request: Request, token: str):
    """Страница прохождения задания."""
    user = require_user(request)
    attempt = get_attempt_by_token(token)
    
    if not attempt:
        raise HTTPException(status_code=404, detail="Попытка не найдена")
    
    if attempt["user_id"] != user["id"]:
        raise HTTPException(status_code=403, detail="Это чужая попытка")
        
    task = get_task(attempt["task_id"])
    return templates.TemplateResponse(
        "attempt.html",
        {"request": request, "user": user, "attempt": attempt, "task": task},
    )



@app.post("/api/submit_result")
async def submit_result(data: dict = Body(...)):
    """API для приёма результатов от HTML-задания."""
    token = data.get("token")
    score = data.get("score")

    if not token or score is None:
        return JSONResponse({"error": "Нужны token и score"}, status_code=400)

    attempt = get_attempt_by_token(token)
    if not attempt:
        return JSONResponse({"error": "Неверный токен"}, status_code=404)

    if attempt["status"] == "finished":
        return JSONResponse({"status": "already_finished", "message": "Результат уже сохранён"})

    # Балл приходит от клиента, поэтому проверяем тип, конечность и диапазон
    try:
        score = float(score)
    except (TypeError, ValueError):
        return JSONResponse({"error": "score должен быть числом"}, status_code=400)

    max_score = attempt["task_max_score"] or 0
    if score != score or not 0 <= score <= max_score:  # score != score отсекает NaN
        return JSONResponse(
            {"error": f"score должен быть числом от 0 до {max_score}"},
            status_code=400,
        )

    # Сохраняем результат
    saved = finish_attempt(
        attempt_id=attempt["id"],
        user_id=attempt["user_id"],
        task_id=attempt["task_id"],
        score=score,
        max_score=max_score,
    )
    if not saved:
        return JSONResponse({"status": "already_finished", "message": "Результат уже сохранён"})

    return {"status": "ok", "message": "Результат сохранён"}


@app.get("/api/attempt_status/{token}")
def attempt_status(token: str):
    """Ученик проверяет статус попытки (завершена или нет)."""
    attempt = get_attempt_by_token(token)
    if not attempt:
        return {"status": "not_found"}
    return {"status": attempt["status"], "score": attempt["score"]}

# ---------- Рейтинг ----------

@app.get("/rating", response_class=HTMLResponse)
def rating_page(request: Request):
    user = require_user(request)
    
    if user["role"] == "teacher":
        # Учитель видит всех
        all_ratings = get_all_ratings()
        return templates.TemplateResponse(
            "rating_teacher.html",
            {"request": request, "user": user, "ratings": all_ratings},
        )
    else:
        # Ученик видит только себя
        my_ratings = get_student_rating(user["id"])
        return templates.TemplateResponse(
            "rating_student.html",
            {"request": request, "user": user, "ratings": my_ratings},
        )

# ---------- Управление учениками ----------


def _list_users():
    """Все пользователи для страницы управления (учителя сверху)."""
    conn = get_db()
    try:
        return conn.execute(
            "SELECT id, login, role, full_name, class_name FROM users "
            "ORDER BY CASE role WHEN 'teacher' THEN 0 ELSE 1 END, class_name, full_name"
        ).fetchall()
    finally:
        conn.close()


@app.get("/teacher/students", response_class=HTMLResponse)
def teacher_students_page(request: Request):
    user = require_teacher(request)
    return templates.TemplateResponse(
        "teacher_students.html",
        {"request": request, "user": user, "students": _list_users(), "error": None},
    )


@app.post("/teacher/students/add")
def add_student(
    request: Request,
    login: str = Form(...),
    password: str = Form(...),
    full_name: str = Form(...),
    class_name: str = Form(""),
    role: str = Form("student"),
):
    user = require_teacher(request)
    from auth import hash_password

    login = login.strip()
    full_name = full_name.strip()
    class_name = (class_name or "").strip()

    if role not in ("student", "teacher"):
        role = "student"
    if role == "teacher":
        class_name = None

    error = None
    if not login or len(login) > 50:
        error = "Логин не должен быть пустым и не длиннее 50 символов"
    elif not full_name or len(full_name) > 100:
        error = "Укажите ФИО (не длиннее 100 символов)"
    elif len(password) < 4 or len(password.encode("utf-8")) > 72:
        error = "Пароль должен быть от 4 до 72 символов"
    else:
        conn = get_db()
        try:
            conn.execute(
                "INSERT INTO users (login, password_hash, role, full_name, class_name) VALUES (?, ?, ?, ?, ?)",
                (login, hash_password(password), role, full_name, class_name),
            )
            conn.commit()
        except sqlite3.IntegrityError:
            error = f"Пользователь с логином «{login}» уже существует"
        finally:
            conn.close()

    if error:
        return templates.TemplateResponse(
            "teacher_students.html",
            {"request": request, "user": user, "students": _list_users(), "error": error},
            status_code=400,
        )
    return RedirectResponse("/teacher/students", status_code=303)

@app.post("/teacher/tasks/{task_id}/delete")
def delete_task(request: Request, task_id: int):
    require_teacher(request)
    conn = get_db()
    # Удаляем сначала связанные данные (попытки, рейтинги)
    conn.execute("DELETE FROM ratings WHERE task_id = ?", (task_id,))
    conn.execute("DELETE FROM attempts WHERE task_id = ?", (task_id,))
    conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
    conn.commit()
    conn.close()
    return RedirectResponse("/tasks", status_code=303)

# ---------- Регистрация учеников ----------

@app.get("/register", response_class=HTMLResponse)
def register_page(request: Request):
    # Если уже залогинен — на главную
    if get_current_user(request):
        return RedirectResponse("/", status_code=303)
    return templates.TemplateResponse("register.html", {"request": request, "error": None})



@app.post("/register")
def register_submit(
    request: Request,
    login: str = Form(...),
    password: str = Form(...),
    full_name: str = Form(...),
    class_name: str = Form(...),
):
    login = login.strip()
    full_name = full_name.strip()
    class_name = class_name.strip()

    error = None
    if not login or len(login) > 50:
        error = "Логин не должен быть пустым и не длиннее 50 символов"
    elif not full_name or len(full_name) > 100:
        error = "Укажите ФИО (не длиннее 100 символов)"
    elif not class_name or len(class_name) > 10:
        error = "Укажите класс (не длиннее 10 символов)"
    elif len(password) < 4 or len(password.encode("utf-8")) > 72:
        error = "Пароль должен быть от 4 до 72 символов"

    if error:
        return templates.TemplateResponse(
            "register.html",
            {"request": request, "error": error},
            status_code=400,
        )

    from auth import hash_password

    conn = get_db()
    try:
        # Проверяем, не занят ли логин
        existing = conn.execute("SELECT id FROM users WHERE login = ?", (login,)).fetchone()
        if existing:
            return templates.TemplateResponse(
                "register.html",
                {"request": request, "error": "Этот логин уже занят. Придумайте другой."},
                status_code=400,
            )

        conn.execute(
            "INSERT INTO users (login, password_hash, role, full_name, class_name) VALUES (?, ?, 'student', ?, ?)",
            (login, hash_password(password), full_name, class_name)
        )
        conn.commit()
    except sqlite3.IntegrityError:
        return templates.TemplateResponse(
            "register.html",
            {"request": request, "error": "Не удалось создать пользователя: такой логин уже существует"},
            status_code=400,
        )
    except Exception:
        logger.exception("Ошибка при регистрации пользователя %s", login)
        return templates.TemplateResponse(
            "register.html",
            {"request": request, "error": "Внутренняя ошибка сервера. Попробуйте позже."},
            status_code=500,
        )
    finally:
        conn.close()

    # После регистрации отправляем на страницу входа
    return RedirectResponse("/login?registered=1", status_code=303)


@app.post("/teacher/students/{user_id}/delete")
def delete_student(request: Request, user_id: int):
    user = require_teacher(request)

    # Защита: нельзя удалить самого себя
    if user["id"] == user_id:
        raise HTTPException(status_code=400, detail="Нельзя удалить самого себя")

    conn = get_db()
    try:
        # Контент, созданный этим пользователем: задания удаляем вместе с чужими
        # попытками и рейтингами по ним, материалы — просто удаляем
        task_ids = [
            r["id"] for r in conn.execute(
                "SELECT id FROM tasks WHERE author_id = ?", (user_id,)
            )
        ]
        for task_id in task_ids:
            conn.execute("DELETE FROM ratings WHERE task_id = ?", (task_id,))
            conn.execute("DELETE FROM attempts WHERE task_id = ?", (task_id,))
            conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
        conn.execute("DELETE FROM materials WHERE author_id = ?", (user_id,))

        # Связанные данные самого пользователя (сессии, попытки, рейтинги)
        conn.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))
        conn.execute("DELETE FROM ratings WHERE user_id = ?", (user_id,))
        conn.execute("DELETE FROM attempts WHERE user_id = ?", (user_id,))

        # Удаляем самого пользователя
        conn.execute("DELETE FROM users WHERE id = ?", (user_id,))
        conn.commit()
    finally:
        conn.close()

    return RedirectResponse("/teacher/students", status_code=303)
