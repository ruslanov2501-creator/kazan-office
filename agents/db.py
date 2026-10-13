import sqlite3
from pathlib import Path
from datetime import datetime

BASE = Path(__file__).resolve().parent.parent
DB_PATH = BASE / "data" / "office.db"


def _connect():
    DB_PATH.parent.mkdir(exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    """Создаёт таблицы, если их нет."""
    with _connect() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS posts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT NOT NULL,
                topic TEXT NOT NULL,
                text TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'draft',
                published_at TEXT,
                file_name TEXT
            )
        """)
        conn.commit()


def add_post(topic: str, text: str, file_name: str = "") -> int:
    """Добавляет пост. Возвращает его ID."""
    with _connect() as conn:
        cur = conn.execute(
            "INSERT INTO posts (created_at, topic, text, status, file_name) "
            "VALUES (?, ?, ?, 'draft', ?)",
            (datetime.now().isoformat(timespec="seconds"), topic, text, file_name),
        )
        conn.commit()
        return cur.lastrowid


def get_post(post_id: int):
    """Возвращает пост по ID или None."""
    with _connect() as conn:
        row = conn.execute("SELECT * FROM posts WHERE id = ?", (post_id,)).fetchone()
        return dict(row) if row else None


def set_status(post_id: int, status: str):
    """Меняет статус поста. Если 'published' — ставит published_at."""
    with _connect() as conn:
        if status == "published":
            conn.execute(
                "UPDATE posts SET status = ?, published_at = ? WHERE id = ?",
                (status, datetime.now().isoformat(timespec="seconds"), post_id),
            )
        else:
            conn.execute(
                "UPDATE posts SET status = ? WHERE id = ?",
                (status, post_id),
            )
        conn.commit()


def update_post_text(post_id: int, new_text: str):
    """Обновляет текст поста (например, после правки)."""
    with _connect() as conn:
        conn.execute(
            "UPDATE posts SET text = ? WHERE id = ?",
            (new_text, post_id),
        )
        conn.commit()


def list_posts(limit: int = 20, status: str = None):
    """Список постов. Если status — только этого статуса."""
    with _connect() as conn:
        if status:
            rows = conn.execute(
                "SELECT id, created_at, topic, status FROM posts "
                "WHERE status = ? ORDER BY id DESC LIMIT ?",
                (status, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT id, created_at, topic, status FROM posts "
                "ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [dict(r) for r in rows]


def stats():
    """Возвращает статистику по статусам."""
    with _connect() as conn:
        total = conn.execute("SELECT COUNT(*) FROM posts").fetchone()[0]
        drafts = conn.execute("SELECT COUNT(*) FROM posts WHERE status='draft'").fetchone()[0]
        published = conn.execute("SELECT COUNT(*) FROM posts WHERE status='published'").fetchone()[0]
        rejected = conn.execute("SELECT COUNT(*) FROM posts WHERE status='rejected'").fetchone()[0]
    return {
        "total": total,
        "draft": drafts,
        "published": published,
        "rejected": rejected,
    }


# Создаём таблицу при импорте модуля
init_db()