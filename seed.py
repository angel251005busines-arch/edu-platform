"""
Создаёт первого учителя, если его нет.
Запускается один раз: python seed.py
"""
from db import init_db, get_db
from auth import hash_password

TEACHER_LOGIN = "teacher"
TEACHER_PASSWORD = "teacher123"
TEACHER_NAME = "Главный учитель"


def main():
    init_db()
    conn = get_db()
    existing = conn.execute(
        "SELECT id FROM users WHERE login = ?", (TEACHER_LOGIN,)
    ).fetchone()

    if existing:
        print(f"Пользователь '{TEACHER_LOGIN}' уже существует. Пропускаю.")
    else:
        conn.execute(
            "INSERT INTO users (login, password_hash, role, full_name) VALUES (?, ?, ?, ?)",
            (TEACHER_LOGIN, hash_password(TEACHER_PASSWORD), "teacher", TEACHER_NAME),
        )
        conn.commit()
        print(f"Создан учитель: логин '{TEACHER_LOGIN}', пароль '{TEACHER_PASSWORD}'")
        print("Смените пароль после первого входа!")

    conn.close()


if __name__ == "__main__":
    main()