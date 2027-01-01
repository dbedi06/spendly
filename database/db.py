import os
import sqlite3
from datetime import date

from werkzeug.security import check_password_hash, generate_password_hash

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(BASE_DIR, "expense_tracker.db")


def get_db():
    """Return a SQLite connection with dict-like rows and FK enforcement."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    """Create all tables if they don't exist. Safe to call repeatedly."""
    conn = get_db()
    try:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id            INTEGER PRIMARY KEY AUTOINCREMENT,
                name          TEXT NOT NULL,
                email         TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                created_at    TEXT DEFAULT (datetime('now'))
            );

            CREATE TABLE IF NOT EXISTS expenses (
                id          INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id     INTEGER NOT NULL,
                amount      REAL NOT NULL,
                category    TEXT NOT NULL,
                date        TEXT NOT NULL,
                description TEXT,
                created_at  TEXT DEFAULT (datetime('now')),
                FOREIGN KEY (user_id) REFERENCES users(id)
            );
            """
        )
        conn.commit()
    finally:
        conn.close()


def seed_db():
    """Insert a demo user and sample expenses, only if no users exist."""
    conn = get_db()
    try:
        user_count = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        if user_count > 0:
            return

        cursor = conn.execute(
            "INSERT INTO users (name, email, password_hash) VALUES (?, ?, ?)",
            ("Demo User", "demo@spendly.com", generate_password_hash("demo123")),
        )
        user_id = cursor.lastrowid

        month_prefix = date.today().strftime("%Y-%m")
        sample_expenses = [
            (12.50, "Food", 1, "Lunch at cafe"),
            (45.00, "Transport", 3, "Monthly metro top-up"),
            (120.00, "Bills", 5, "Electricity bill"),
            (30.00, "Health", 8, "Pharmacy"),
            (15.99, "Entertainment", 12, "Movie tickets"),
            (89.90, "Shopping", 16, "New shoes"),
            (8.75, "Other", 20, "Gift wrap"),
            (64.30, "Food", 25, "Weekly groceries"),
        ]
        conn.executemany(
            "INSERT INTO expenses (user_id, amount, category, date, description) "
            "VALUES (?, ?, ?, ?, ?)",
            [
                (user_id, amount, category, f"{month_prefix}-{day:02d}", description)
                for amount, category, day, description in sample_expenses
            ],
        )
        conn.commit()
    finally:
        conn.close()


def get_user_by_email(email):
    """Return the user row for this email, or None if not registered."""
    conn = get_db()
    try:
        return conn.execute(
            "SELECT id, name, email, password_hash, created_at "
            "FROM users WHERE email = ?",
            (email,),
        ).fetchone()
    finally:
        conn.close()


def get_user_by_id(user_id):
    """Return the user row for this id without the password hash, or None."""
    conn = get_db()
    try:
        return conn.execute(
            "SELECT id, name, email, created_at FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()
    finally:
        conn.close()


def authenticate_user(email, password):
    """Return the user row if email and password match, otherwise None."""
    user = get_user_by_email(email)
    if user and check_password_hash(user["password_hash"], password):
        return user
    return None


def create_user(name, email, password):
    """Insert a new user with a hashed password and return its id.

    Raises sqlite3.IntegrityError if the email is already registered.
    """
    conn = get_db()
    try:
        cursor = conn.execute(
            "INSERT INTO users (name, email, password_hash) VALUES (?, ?, ?)",
            (name, email, generate_password_hash(password)),
        )
        conn.commit()
        return cursor.lastrowid
    finally:
        conn.close()


# Optional inclusive date bounds. Pass date_range_params() after the user id.
DATE_RANGE_SQL = "AND (? IS NULL OR date >= ?) AND (? IS NULL OR date <= ?) "


def date_range_params(date_from, date_to):
    """Return the parameters for DATE_RANGE_SQL, in order."""
    return (date_from, date_from, date_to, date_to)


def get_recent_expenses(user_id, limit=10, date_from=None, date_to=None):
    """Return the user's most recent expense rows, newest first.

    date_from and date_to are inclusive YYYY-MM-DD dates; None means no limit.
    """
    conn = get_db()
    try:
        return conn.execute(
            "SELECT id, date, description, category, amount "
            "FROM expenses WHERE user_id = ? " + DATE_RANGE_SQL
            + "ORDER BY date DESC, id DESC LIMIT ?",
            (user_id, *date_range_params(date_from, date_to), limit),
        ).fetchall()
    finally:
        conn.close()


def get_expense_stats(user_id, date_from=None, date_to=None):
    """Return total spent, transaction count and top category for a user.

    date_from and date_to are inclusive YYYY-MM-DD dates; None means no limit.
    """
    conn = get_db()
    try:
        totals = conn.execute(
            "SELECT COALESCE(ROUND(SUM(amount), 2), 0) AS total_spent, "
            "COUNT(*) AS transaction_count "
            "FROM expenses WHERE user_id = ? " + DATE_RANGE_SQL,
            (user_id, *date_range_params(date_from, date_to)),
        ).fetchone()
        top = conn.execute(
            "SELECT category FROM expenses WHERE user_id = ? " + DATE_RANGE_SQL
            + "GROUP BY category "
            "ORDER BY ROUND(SUM(amount), 2) DESC, category LIMIT 1",
            (user_id, *date_range_params(date_from, date_to)),
        ).fetchone()
        return {
            "total_spent": totals["total_spent"],
            "transaction_count": totals["transaction_count"],
            "top_category": top["category"] if top else None,
        }
    finally:
        conn.close()


def get_category_totals(user_id, date_from=None, date_to=None):
    """Return the user's spending per category, highest total first.

    date_from and date_to are inclusive YYYY-MM-DD dates; None means no limit.
    """
    conn = get_db()
    try:
        return conn.execute(
            "SELECT category AS name, ROUND(SUM(amount), 2) AS total "
            "FROM expenses WHERE user_id = ? " + DATE_RANGE_SQL
            + "GROUP BY category ORDER BY total DESC, category",
            (user_id, *date_range_params(date_from, date_to)),
        ).fetchall()
    finally:
        conn.close()
