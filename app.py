"""
Главный файл. Здесь все страницы и API.
Запуск: uvicorn app:app --host 0.0.0.0 --port 8000
"""
from pathlib import Path

from fastapi import FastAPI, Request, Form, Depends, HTTPException, UploadFile, File
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates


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

# Шаблоны и статика
BASE_DIR = Path(__file__).parent
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")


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
def login_page(request: Request):
    if get_current_user(request):
        return RedirectResponse("/", status_code=303)
    return templates.TemplateResponse("login.html", {"request": request, "error": None})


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
    delete_material(material_id, user["id"])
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


from fastapi import Body
from fastapi.responses import JSONResponse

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

    # Сохраняем результат
    finish_attempt(
        attempt_id=attempt["id"],
        user_id=attempt["user_id"],
        task_id=attempt["task_id"],
        score=float(score),
        max_score=attempt["max_score"]
    )
    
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

@app.get("/teacher/students", response_class=HTMLResponse)
def teacher_students_page(request: Request):
    user = require_teacher(request)
    conn = get_db()
    students = conn.execute("SELECT id, login, full_name, class_name FROM users WHERE role = 'student' ORDER BY class_name, full_name").fetchall()
    conn.close()
    return templates.TemplateResponse("teacher_students.html", {"request": request, "user": user, "students": students})

@app.post("/teacher/students/add")
def add_student(
    request: Request,
    login: str = Form(...),
    password: str = Form(...),
    full_name: str = Form(...),
    class_name: str = Form(""), # Для учителей класс не нужен, поэтому по умолчанию пустая строка
    role: str = Form("student"), # <-- Добавили роль
):
    require_teacher(request)
    from auth import hash_password
    conn = get_db()
    
    # Если добавляем учителя, класс обнуляем
    if role == "teacher":
        class_name = None
        
    try:
        conn.execute(
            "INSERT INTO users (login, password_hash, role, full_name, class_name) VALUES (?, ?, ?, ?, ?)",
            (login, hash_password(password), role, full_name, class_name)
        )
        conn.commit()
    except Exception as e:
        pass # Если логин занят, просто проигнорируем (или можно добавить вывод ошибки)
    conn.close()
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
    from auth import hash_password
    conn = get_db()
    
    # Проверяем, не занят ли логин
    existing = conn.execute("SELECT id FROM users WHERE login = ?", (login,)).fetchone()
    if existing:
        conn.close()
        return templates.TemplateResponse(
            "register.html",
            {"request": request, "error": "Этот логин уже занят. Придумайте другой."},
            status_code=400,
        )

    try:
        conn.execute(
            "INSERT INTO users (login, password_hash, role, full_name, class_name) VALUES (?, ?, 'student', ?, ?)",
            (login, hash_password(password), full_name, class_name)
        )
        conn.commit()
    except Exception as e:
        conn.close()
        return templates.TemplateResponse(
            "register.html",
            {"request": request, "error": f"Ошибка базы данных: {e}"},
            status_code=500,
        )

@app.post("/teacher/students/{user_id}/delete")
def delete_student(request: Request, user_id: int):
    user = require_teacher(request)
    
    # Защита: нельзя удалить самого себя
    if user["id"] == user_id:
        raise HTTPException(status_code=400, detail="Нельзя удалить самого себя")
        
    conn = get_db()
    
    # Удаляем связанные данные (сессии, попытки, рейтинги)
    conn.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))
    conn.execute("DELETE FROM ratings WHERE user_id = ?", (user_id,))
    conn.execute("DELETE FROM attempts WHERE user_id = ?", (user_id,))
    
    # Удаляем самого пользователя
    conn.execute("DELETE FROM users WHERE id = ?", (user_id,))
    conn.commit()
    conn.close()
    
    return RedirectResponse("/teacher/students", status_code=303)
   

    conn.close()
    # После регистрации отправляем на страницу входа
    return RedirectResponse("/login?registered=1", status_code=303)