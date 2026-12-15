"""
Авторизация: хэширование паролей, создание/проверка сессий,
получение текущего пользователя из cookie.
"""

import secrets

from fastapi import Request, HTTPException
from passlib.context import CryptContext

from db import get_db

# bcrypt — стандарт для паролей. Хэш нельзя расшифровать, только сравнить.
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

SESSION_COOKIE = "session_token"
SESSION_TTL_DAYS = 7


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    return pwd_context.verify(password, password_hash)



def create_session(user_id: int) -> str:
    """Создаёт сессию в БД, возвращает токен."""
    token = secrets.token_urlsafe(32)  # 32 случайных байта -> строка
    conn = get_db()
    try:
        # Заодно чистим просроченные сессии, чтобы таблица не разрасталась
        conn.execute("DELETE FROM sessions WHERE expires_at <= datetime('now')")
        # Срок храним в том же формате, что и datetime('now') в SQLite:
        # иначе строковое сравнение в get_user_by_token работает неверно
        conn.execute(
            "INSERT INTO sessions (token, user_id, expires_at) VALUES (?, ?, datetime('now', ?))",
            (token, user_id, f"+{SESSION_TTL_DAYS} days"),
        )
        conn.commit()
    finally:
        conn.close()
    return token


def delete_session(token: str) -> None:
    conn = get_db()
    conn.execute("DELETE FROM sessions WHERE token = ?", (token,))
    conn.commit()
    conn.close()


def get_user_by_token(token: str):
    """Возвращает пользователя по токену сессии или None."""
    if not token:
        return None
    conn = get_db()
    row = conn.execute("""
        SELECT u.id, u.login, u.role, u.full_name
        FROM sessions s
        JOIN users u ON u.id = s.user_id
        WHERE s.token = ? AND s.expires_at > datetime('now')
    """, (token,)).fetchone()
    conn.close()
    return row


def get_current_user(request: Request):
    """
    FastAPI-зависимость: достаёт пользователя из cookie.
    Если не залогинен — возвращает None (страницы сами решают, редиректить или нет).
    """
    token = request.cookies.get(SESSION_COOKIE)
    return get_user_by_token(token)


def require_user(request: Request):
    """Зависимость: пользователь обязателен, иначе 401."""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="Требуется вход")
    return user


def require_teacher(request: Request):
    """Зависимость: только учитель."""
    user = require_user(request)
    if user["role"] != "teacher":
        raise HTTPException(status_code=403, detail="Только для учителя")
    return user
