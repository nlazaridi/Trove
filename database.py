import sqlite3
import json
import math
from typing import Optional

DB_PATH = "trove.db"


def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with get_conn() as conn:
        # Migrate old 'videos' table if it exists (must run before CREATE TABLE)
        try:
            conn.execute("ALTER TABLE videos RENAME TO items")
            conn.commit()
        except Exception:
            pass  # Already named 'items' or doesn't exist

        conn.execute("""
            CREATE TABLE IF NOT EXISTS items (
                id              INTEGER PRIMARY KEY AUTOINCREMENT,
                url             TEXT NOT NULL,
                title           TEXT DEFAULT '',
                thumbnail       TEXT DEFAULT '',
                description     TEXT DEFAULT '',
                summary         TEXT DEFAULT '',
                themes          TEXT DEFAULT '[]',
                status          TEXT DEFAULT 'unwatched',
                notes           TEXT DEFAULT '',
                reminder_date   TEXT,
                created_at      TEXT DEFAULT (datetime('now'))
            )
        """)
        conn.commit()
        # Migrations: add new columns if they don't exist yet
        for col_sql in [
            "ALTER TABLE items ADD COLUMN embedding   TEXT",
            "ALTER TABLE items ADD COLUMN item_type   TEXT DEFAULT 'video'",
            "ALTER TABLE items ADD COLUMN file_path   TEXT DEFAULT ''",
            "ALTER TABLE items ADD COLUMN view_count  INTEGER",
            "ALTER TABLE items ADD COLUMN upload_date TEXT",
        ]:
            try:
                conn.execute(col_sql)
                conn.commit()
            except Exception:
                pass  # Column already exists


def _row(row, _keep_embedding=False) -> dict:
    d = dict(row)
    d["themes"] = json.loads(d.get("themes") or "[]")
    if not _keep_embedding:
        d.pop("embedding", None)
    return d


def create_item(url="", title="", thumbnail="", description="",
                summary="", themes=None, notes="", reminder_date=None,
                item_type="video", file_path="", view_count=None, upload_date=None):
    with get_conn() as conn:
        cur = conn.execute("""
            INSERT INTO items
              (url, title, thumbnail, description, summary, themes, notes,
               reminder_date, item_type, file_path, view_count, upload_date)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (url, title, thumbnail, description, summary,
               json.dumps(themes or []), notes, reminder_date,
               item_type, file_path or "", view_count, upload_date))
        conn.commit()
        return get_item(cur.lastrowid)


def get_item(item_id: int) -> Optional[dict]:
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
        return _row(row) if row else None


_SORT_MAP = {
    'newest':      'created_at DESC',
    'oldest':      'created_at ASC',
    'az':          'title ASC',
    'views':       'CAST(view_count AS INTEGER) DESC',
    'upload_date': 'upload_date DESC',
}


def get_items(theme=None, status=None, search=None, item_type=None, sort=None) -> list:
    order = _SORT_MAP.get(sort, 'created_at DESC')
    with get_conn() as conn:
        query = "SELECT * FROM items WHERE 1=1"
        params = []

        if status:
            query += " AND status = ?"
            params.append(status)

        if item_type:
            query += " AND item_type = ?"
            params.append(item_type)

        if search:
            s = f"%{search}%"
            query += " AND (title LIKE ? OR summary LIKE ? OR notes LIKE ?)"
            params.extend([s, s, s])

        query += f" ORDER BY {order}"
        rows = conn.execute(query, params).fetchall()

    result = [_row(r) for r in rows]

    if theme:
        result = [v for v in result if theme in v["themes"]]

    return result


def update_item(item_id: int, fields: dict) -> Optional[dict]:
    if not fields:
        return get_item(item_id)

    if "themes" in fields and isinstance(fields["themes"], list):
        fields["themes"] = json.dumps(fields["themes"])

    set_parts = []
    values = []
    for k, v in fields.items():
        set_parts.append(f"{k} = ?")
        values.append(v)

    values.append(item_id)
    with get_conn() as conn:
        conn.execute(
            f"UPDATE items SET {', '.join(set_parts)} WHERE id = ?",
            values
        )
        conn.commit()

    return get_item(item_id)


def delete_item(item_id: int):
    with get_conn() as conn:
        conn.execute("DELETE FROM items WHERE id = ?", (item_id,))
        conn.commit()


def update_item_embedding(item_id: int, embedding: list):
    with get_conn() as conn:
        conn.execute(
            "UPDATE items SET embedding = ? WHERE id = ?",
            (json.dumps(embedding), item_id)
        )
        conn.commit()


def get_items_without_embeddings() -> list:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM items WHERE embedding IS NULL OR embedding = ''"
        ).fetchall()
    return [_row(r) for r in rows]


def _cosine_sim(a: list, b: list) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    ma  = math.sqrt(sum(x * x for x in a))
    mb  = math.sqrt(sum(x * x for x in b))
    return dot / (ma * mb) if ma and mb else 0.0


def semantic_search(query_embedding: list, theme=None, status=None, item_type=None) -> list:
    with get_conn() as conn:
        q = "SELECT * FROM items WHERE embedding IS NOT NULL AND embedding != ''"
        params = []
        if status:
            q += " AND status = ?"
            params.append(status)
        if item_type:
            q += " AND item_type = ?"
            params.append(item_type)
        rows = conn.execute(q, params).fetchall()

    scored = []
    for row in rows:
        d = _row(row, _keep_embedding=True)
        raw = d.pop("embedding", None)
        if not raw:
            continue
        emb = json.loads(raw)
        score = _cosine_sim(query_embedding, emb)
        d["_score"] = score
        scored.append(d)

    scored.sort(key=lambda v: v["_score"], reverse=True)

    if theme:
        scored = [v for v in scored if theme in v["themes"]]

    for v in scored:
        v.pop("_score", None)

    return scored


def get_all_themes() -> list:
    with get_conn() as conn:
        rows = conn.execute("SELECT themes FROM items").fetchall()
    themes = set()
    for row in rows:
        for t in json.loads(row["themes"] or "[]"):
            themes.add(t)
    return sorted(themes)
