import sqlite3
from contextlib import closing
from pathlib import Path

DB = Path(__file__).with_name("tracker.db")


def run(query, params=()):
    """Run one SQL query and return the rows."""
    with closing(sqlite3.connect(DB)) as conn:
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        with conn:  # saves the changes
            return conn.execute(query, params).fetchall()


def init_db():
    run("""CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT NOT NULL UNIQUE,
        password TEXT NOT NULL,
        budget REAL NOT NULL DEFAULT 0)""")
    run("""CREATE TABLE IF NOT EXISTS expenses (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        date TEXT NOT NULL,
        category TEXT NOT NULL,
        amount REAL NOT NULL CHECK (amount > 0),
        note TEXT NOT NULL DEFAULT '')""")
