"""
Работа с заданиями и попытками.
"""
import secrets
from db import get_db


def list_tasks(only_published: bool = True):
    """Возвращает список заданий (без html_content)."""
    conn = get_db()
    query = """
        SELECT t.id, t.title, t.max_score, t.created_at, u.full_name AS author_name
        FROM tasks t
        JOIN users u ON u.id = t.author_id
    """
    if only_published:
        query += " WHERE t.is_published = 1"
    query += " ORDER BY t.created_at DESC"
    rows = conn.execute(query).fetchall()
    conn.close()
    return rows


def get_task(task_id: int):
    """Возвращает задание целиком."""
    conn = get_db()
    row = conn.execute("""
        SELECT t.id, t.title, t.html_content, t.max_score, t.created_at,
               u.full_name AS author_name
        FROM tasks t
        JOIN users u ON u.id = t.author_id
        WHERE t.id = ?
    """, (task_id,)).fetchone()
    conn.close()
    return row


def create_task(title: str, html_content: str, max_score: int, author_id: int) -> int:
    """Создаёт задание, возвращает его id."""
    conn = get_db()
    cur = conn.execute(
        "INSERT INTO tasks (title, html_content, max_score, author_id) VALUES (?, ?, ?, ?)",
        (title, html_content, max_score, author_id),
    )
    conn.commit()
    task_id = cur.lastrowid
    conn.close()
    return task_id



def create_attempt(user_id: int, task_id: int) -> dict:
    """Создаёт попытку, возвращает её данные (включая токен)."""
    token = secrets.token_urlsafe(32)
    conn = get_db()
    try:
        # Достаём задание, чтобы знать max_score и сохранить его в попытку
        task = conn.execute("SELECT max_score FROM tasks WHERE id = ?", (task_id,)).fetchone()
        max_score = task["max_score"] if task else 0
        cur = conn.execute(
            "INSERT INTO attempts (user_id, task_id, token, max_score) VALUES (?, ?, ?, ?)",
            (user_id, task_id, token, max_score),
        )
        conn.commit()
        attempt_id = cur.lastrowid
    finally:
        conn.close()
    return {
        "id": attempt_id,
        "token": token,
        "task_id": task_id,
        "max_score": max_score,
    }


def get_attempt_by_token(token: str):
    """Ищет попытку по токену."""
    conn = get_db()
    row = conn.execute("""

        SELECT a.*, t.title as task_title, t.max_score as task_max_score
        FROM attempts a
        JOIN tasks t ON t.id = a.task_id
        WHERE a.token = ?
    """, (token,)).fetchone()
    conn.close()
    return row



def finish_attempt(attempt_id: int, user_id: int, task_id: int, score: float, max_score: int) -> bool:
    """Сохраняет результат попытки и обновляет рейтинг.

    Возвращает False, если попытка уже была завершена ранее (повторная отправка).
    """
    conn = get_db()
    try:
        cur = conn.execute("""
            UPDATE attempts
            SET finished_at = datetime('now'), score = ?, max_score = ?, status = 'finished'
            WHERE id = ? AND status = 'in_progress'
        """, (score, max_score, attempt_id))

        # Попытку уже закрыли другим запросом — рейтинг не трогаем
        if cur.rowcount == 0:
            conn.rollback()
            return False

        # 2. Обновляем рейтинг (если попытка уже была — берём лучший балл)
        existing = conn.execute(
            "SELECT id, best_score, attempts_count FROM ratings WHERE user_id = ? AND task_id = ?",
            (user_id, task_id)
        ).fetchone()

        if existing:
            new_best = max(existing["best_score"] or 0, score)
            if max_score:
                new_best = min(new_best, max_score)
            new_count = (existing["attempts_count"] or 0) + 1
            conn.execute("""
                UPDATE ratings
                SET best_score = ?, attempts_count = ?, last_attempt_at = datetime('now')
                WHERE id = ?
            """, (new_best, new_count, existing["id"]))
        else:
            conn.execute("""
                INSERT INTO ratings (user_id, task_id, best_score, attempts_count, last_attempt_at)
                VALUES (?, ?, ?, 1, datetime('now'))
            """, (user_id, task_id, score))

        conn.commit()
        return True
    finally:
        conn.close()

def get_student_rating(user_id: int):
    """Возвращает рейтинг конкретного ученика по всем заданиям."""
    conn = get_db()
    rows = conn.execute("""
        SELECT r.best_score, r.attempts_count, r.last_attempt_at,
               t.title as task_title, t.max_score
        FROM ratings r
        JOIN tasks t ON t.id = r.task_id
        WHERE r.user_id = ?
        ORDER BY r.last_attempt_at DESC
    """, (user_id,)).fetchall()
    conn.close()
    return rows


def get_all_ratings():
    """Возвращает общую таблицу рейтинга для учителя с классами."""
    conn = get_db()
    rows = conn.execute("""
        SELECT u.full_name, u.login, u.class_name, 
               t.title as task_title, 
               r.best_score, t.max_score, r.attempts_count
        FROM ratings r
        JOIN users u ON u.id = r.user_id
        JOIN tasks t ON t.id = r.task_id
        ORDER BY u.class_name, u.full_name, t.title
    """).fetchall()
    conn.close()
    return rows
