from db import get_db
from auth import hash_password

conn = get_db()
try:
    conn.execute(
        "INSERT INTO users (login, password_hash, role, full_name) VALUES (?, ?, ?, ?)",
        ("student", hash_password("student123"), "student", "Тестовый ученик"),
    )
    conn.commit()
    print("Ученик создан: student / student123")
except Exception as e:
    print("Ошибка:", e)
finally:
    conn.close()