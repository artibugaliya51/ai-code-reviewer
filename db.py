"""Reviews ko PostgreSQL me save karna aur padhna.

Tables banane ke liye ek baar chalao: python db.py
"""

import os
import sys
from contextlib import contextmanager
from pathlib import Path

import psycopg
from dotenv import load_dotenv
from psycopg.rows import dict_row

CONNECT_TIMEOUT = 10  # second
SCHEMA_FILE = Path(__file__).with_name("schema.sql")


class DatabaseError(Exception):
    """Database ka kaam nahi ho paya. Isme password ya andar ka error text nahi hota."""


@contextmanager
def connect():
    """Ek connection = ek transaction: sab theek to commit, error aaye to rollback."""
    load_dotenv()
    url = os.getenv("DATABASE_URL")
    if not url:
        raise DatabaseError("DATABASE_URL set nahi hai")
    try:
        with psycopg.connect(
            url,
            connect_timeout=CONNECT_TIMEOUT,
            row_factory=dict_row,
            prepare_threshold=None,  # Neon ke pooler ke saath prepared statements band
        ) as conn:
            yield conn
    except psycopg.Error as error:
        # Asli error text me host ya user ho sakta hai, isliye sirf uska type.
        raise DatabaseError(f"{type(error).__name__}, code {error.sqlstate}") from None


def create_tables():
    with connect() as conn:
        conn.execute(SCHEMA_FILE.read_text(encoding="utf-8"))


def save_review(filename, model, issues):
    """Review aur uske issues ek saath save karta hai, review ki id lautata hai."""
    with connect() as conn, conn.cursor() as cur:
        cur.execute(
            "INSERT INTO reviews (filename, model) VALUES (%s, %s) RETURNING id",
            (filename, model),
        )
        review_id = cur.fetchone()["id"]
        cur.executemany(
            "INSERT INTO issues (review_id, line, severity, problem, fix)"
            " VALUES (%s, %s, %s, %s, %s)",
            [
                (review_id, i["line"], i["severity"], i["problem"], i["fix"])
                for i in issues
            ],
        )
    return review_id


def list_reviews(limit):
    with connect() as conn:
        return conn.execute(
            "SELECT id, filename, model, created_at FROM reviews"
            " ORDER BY created_at DESC, id DESC LIMIT %s",
            (limit,),
        ).fetchall()


def get_review(review_id):
    """Review aur uske issues. Na mile to None."""
    with connect() as conn:
        review = conn.execute(
            "SELECT id, filename, model, created_at FROM reviews WHERE id = %s",
            (review_id,),
        ).fetchone()
        if review is None:
            return None
        review["issues"] = conn.execute(
            "SELECT line, severity, problem, fix FROM issues"
            " WHERE review_id = %s ORDER BY id",
            (review_id,),
        ).fetchall()
        return review


if __name__ == "__main__":
    try:
        create_tables()
    except DatabaseError as error:
        sys.exit(f"Error: tables nahi bane ({error})")
    print("Tables taiyaar hain.")
