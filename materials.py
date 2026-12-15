"""
Работа с материалами: список, просмотр, загрузка.
"""
from db import get_db


def list_materials(only_published: bool = True):
    """Возвращает список материалов (без html_content — он тяжёлый)."""
    conn = get_db()
    query = """
        SELECT m.id, m.title, m.created_at, u.full_name AS author_name
        FROM materials m
        JOIN users u ON u.id = m.author_id
    """
    if only_published:
        query += " WHERE m.is_published = 1"
    query += " ORDER BY m.created_at DESC"
    rows = conn.execute(query).fetchall()
    conn.close()
    return rows


def get_material(material_id: int):
    """Возвращает материал целиком (включая html_content) или None."""
    conn = get_db()
    row = conn.execute("""
        SELECT m.id, m.title, m.html_content, m.created_at,
               u.full_name AS author_name
        FROM materials m
        JOIN users u ON u.id = m.author_id
        WHERE m.id = ?
    """, (material_id,)).fetchone()
    conn.close()
    return row


def create_material(title: str, html_content: str, author_id: int) -> int:
    """Создаёт материал, возвращает его id."""
    conn = get_db()
    cur = conn.execute(
        "INSERT INTO materials (title, html_content, author_id) VALUES (?, ?, ?)",
        (title, html_content, author_id),
    )
    conn.commit()
    material_id = cur.lastrowid
    conn.close()
    return material_id


def delete_material(material_id: int, author_id: int) -> bool:
    """Удаляет материал, только если автор совпадает. Возвращает True при успехе."""
    conn = get_db()
    cur = conn.execute(
        "DELETE FROM materials WHERE id = ? AND author_id = ?",
        (material_id, author_id),
    )
    conn.commit()
    deleted = cur.rowcount > 0
    conn.close()
    return deleted
