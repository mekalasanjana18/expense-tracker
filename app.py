import csv
import io
import secrets
import sqlite3
from datetime import date, timedelta
from functools import wraps
from pathlib import Path

from flask import (Flask, Response, abort, flash, g, redirect,
                   render_template, request, session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash

from db import init_db, run

CATEGORIES = {"Food": "#f97316", "Travel": "#0ea5e9", "Books": "#8b5cf6",
              "Fun": "#ec4899", "Bills": "#eab308", "Other": "#14b8a6"}

app = Flask(__name__)

# A random secret key, created once and never uploaded to GitHub
key_file = Path(__file__).with_name("secret.key")
if not key_file.exists():
    key_file.write_text(secrets.token_hex(32))
app.secret_key = key_file.read_text()

init_db()


@app.before_request
def load_user_and_check_form():
    g.user = None
    if "user_id" in session:
        rows = run("SELECT * FROM users WHERE id = ?", (session["user_id"],))
        g.user = rows[0] if rows else None
    # Block forms sent from other websites (CSRF protection)
    if request.method == "POST":
        token = session.get("token")
        if not token or request.form.get("token") != token:
            abort(400)


@app.context_processor
def shared_values():
    if "token" not in session:
        session["token"] = secrets.token_hex(16)
    return {"token": session["token"], "colors": CATEGORIES}


def login_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if g.user is None:
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapper


def read_expense_form():
    """Return (date, category, amount, note), or None if something is wrong."""
    try:
        day = date.fromisoformat(request.form["date"]).isoformat()
        amount = round(float(request.form["amount"]), 2)
    except (KeyError, ValueError):
        return None
    category = request.form.get("category")
    if not 0 < amount <= 10_000_000 or category not in CATEGORIES:
        return None
    return day, category, amount, request.form.get("note", "").strip()[:100]


def start_session(user_id):
    session.clear()
    session["user_id"] = user_id


@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        username = request.form.get("username", "").strip().lower()
        password = request.form.get("password", "")
        if len(username) < 3 or len(password) < 6:
            flash("Username needs 3+ characters and password 6+.", "error")
        else:
            try:
                run("INSERT INTO users (username, password) VALUES (?, ?)",
                    (username, generate_password_hash(password)))
            except sqlite3.IntegrityError:
                flash("That username is taken.", "error")
            else:
                start_session(run("SELECT id FROM users WHERE username = ?", (username,))[0]["id"])
                return redirect(url_for("home"))
    return render_template("auth.html", mode="register")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "").strip().lower()
        rows = run("SELECT * FROM users WHERE username = ?", (username,))
        if rows and check_password_hash(rows[0]["password"], request.form.get("password", "")):
            start_session(rows[0]["id"])
            return redirect(url_for("home"))
        flash("Wrong username or password.", "error")
    return render_template("auth.html", mode="login")


@app.post("/demo")
def demo():
    """Create a throwaway account with sample data, so visitors can try the app."""
    username = "demo-" + secrets.token_hex(6)
    run("INSERT INTO users (username, password, budget) VALUES (?, ?, ?)",
        (username, generate_password_hash(secrets.token_hex(16)), 6000))
    user_id = run("SELECT id FROM users WHERE username = ?", (username,))[0]["id"]
    samples = [(0, "Food", 120, "Canteen lunch"), (1, "Travel", 60, "Bus fare"),
               (2, "Books", 450, "DBMS textbook"), (3, "Fun", 300, "Movie"),
               (4, "Bills", 299, "Mobile recharge"), (5, "Food", 240, "Dinner with friends"),
               (35, "Food", 900, "Mess fee"), (40, "Travel", 500, "Train ticket")]
    for days_ago, category, amount, note in samples:
        run("INSERT INTO expenses (user_id, date, category, amount, note) VALUES (?, ?, ?, ?, ?)",
            (user_id, (date.today() - timedelta(days=days_ago)).isoformat(), category, amount, note))
    start_session(user_id)
    return redirect(url_for("home"))


@app.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


def selected_month():
    month = request.args.get("month", "")
    try:
        date.fromisoformat(month + "-01")
        return month
    except ValueError:
        return date.today().strftime("%Y-%m")


@app.route("/")
@login_required
def home():
    month = selected_month()
    search = request.args.get("q", "").strip()
    expenses = run("""SELECT * FROM expenses WHERE user_id = ? AND substr(date, 1, 7) = ?
                      ORDER BY date DESC, id DESC""", (g.user["id"], month))
    totals = run("""SELECT category, SUM(amount) AS total FROM expenses
                    WHERE user_id = ? AND substr(date, 1, 7) = ?
                    GROUP BY category ORDER BY total DESC""", (g.user["id"], month))
    total = sum(row["total"] for row in totals)

    # Build the donut chart: each category gets a slice of the circle
    slices, start = [], 0
    for row in totals:
        end = start + row["total"] / total * 100
        slices.append(f"{CATEGORIES[row['category']]} {start:.2f}% {end:.2f}%")
        start = end

    if search:
        expenses = [e for e in expenses
                    if search.lower() in f"{e['category']} {e['note']}".lower()]

    budget = g.user["budget"]
    return render_template(
        "index.html", expenses=expenses, totals=totals, total=total, month=month,
        search=search, budget=budget, donut=", ".join(slices),
        used=(total / budget * 100) if budget else 0,
        today=date.today().isoformat())


@app.post("/add")
@login_required
def add():
    data = read_expense_form()
    if data is None:
        flash("Please enter a valid date and amount.", "error")
        return redirect(url_for("home"))
    run("INSERT INTO expenses (user_id, date, category, amount, note) VALUES (?, ?, ?, ?, ?)",
        (g.user["id"], *data))
    flash("Expense added.", "ok")
    return redirect(url_for("home", month=data[0][:7]))


@app.route("/edit/<int:expense_id>", methods=["GET", "POST"])
@login_required
def edit(expense_id):
    # "AND user_id = ?" stops people from touching someone else's data
    rows = run("SELECT * FROM expenses WHERE id = ? AND user_id = ?", (expense_id, g.user["id"]))
    if not rows:
        abort(404)
    if request.method == "POST":
        data = read_expense_form()
        if data:
            run("""UPDATE expenses SET date = ?, category = ?, amount = ?, note = ?
                   WHERE id = ? AND user_id = ?""", (*data, expense_id, g.user["id"]))
            flash("Expense updated.", "ok")
            return redirect(url_for("home", month=data[0][:7]))
        flash("Please enter a valid date and amount.", "error")
    return render_template("edit.html", e=rows[0])


@app.post("/delete/<int:expense_id>")
@login_required
def delete(expense_id):
    run("DELETE FROM expenses WHERE id = ? AND user_id = ?", (expense_id, g.user["id"]))
    flash("Expense deleted.", "ok")
    return redirect(url_for("home", month=request.form.get("month")))


@app.post("/budget")
@login_required
def set_budget():
    try:
        budget = float(request.form["budget"])
        if not 0 <= budget <= 10_000_000:
            raise ValueError
    except (KeyError, ValueError):
        flash("Please enter a valid budget.", "error")
    else:
        run("UPDATE users SET budget = ? WHERE id = ?", (budget, g.user["id"]))
        flash("Budget saved.", "ok")
    return redirect(url_for("home"))


def safe_cell(text):
    """Stop spreadsheet apps from treating a note as a formula."""
    return "'" + text if text.startswith(("=", "+", "-", "@")) else text


@app.route("/export")
@login_required
def export():
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["Date", "Category", "Amount", "Note"])
    for e in run("SELECT * FROM expenses WHERE user_id = ? ORDER BY date", (g.user["id"],)):
        writer.writerow([e["date"], e["category"], e["amount"], safe_cell(e["note"])])
    return Response(output.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": "attachment; filename=expenses.csv"})


if __name__ == "__main__":
    app.run(debug=True)
