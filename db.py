import sqlite3
from contextlib import closing

DB = "expenses.db"

def run(query, params=()):
    with closing(sqlite3.connect(DB)) as conn:
        with conn:  # saves the changes
            return conn.execute(query, params).fetchall()

def init_db():
    run("""CREATE TABLE IF NOT EXISTS expenses (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        date TEXT NOT NULL,
        category TEXT NOT NULL,
        amount REAL NOT NULL,
        note TEXT)""")

def add_expense(date, category, amount, note):
    run("INSERT INTO expenses (date, category, amount, note) VALUES (?, ?, ?, ?)",
        (date, category, amount, note))

def get_expenses():
    return run("SELECT id, date, category, amount, note FROM expenses ORDER BY date DESC")

def delete_expense(expense_id):
    run("DELETE FROM expenses WHERE id = ?", (expense_id,))