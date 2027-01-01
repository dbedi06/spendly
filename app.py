import os
import sqlite3
from datetime import date, datetime, timedelta

from flask import Flask, flash, redirect, render_template, request, session, url_for

from database.db import (
    authenticate_user,
    create_user,
    get_category_totals,
    get_db,
    get_expense_stats,
    get_recent_expenses,
    get_user_by_email,
    get_user_by_id,
    init_db,
    seed_db,
)

app = Flask(__name__)
# Dev-only fallback; set SECRET_KEY in the environment for any real deployment.
app.secret_key = os.environ.get("SECRET_KEY", "dev-secret-change-me")

with app.app_context():
    init_db()
    seed_db()


# ------------------------------------------------------------------ #
# Routes                                                              #
# ------------------------------------------------------------------ #

@app.route("/")
def landing():
    if session.get("user_id"):
        return redirect(url_for("profile"))

    return render_template("landing.html")


DUPLICATE_EMAIL_ERROR = "An account with that email already exists."


def validate_registration(name, email, password):
    """Return the first validation error message, or None if input is valid."""
    if not name or not email or not password:
        return "All fields are required."
    if "@" not in email:
        return "Please enter a valid email address."
    if len(password) < 8:
        return "Password must be at least 8 characters."
    if get_user_by_email(email):
        return DUPLICATE_EMAIL_ERROR
    return None


@app.route("/register", methods=["GET", "POST"])
def register():
    if session.get("user_id"):
        return redirect(url_for("profile"))

    if request.method == "GET":
        return render_template("register.html")

    name = request.form.get("name", "").strip()
    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")

    error = validate_registration(name, email, password)
    if error is None:
        try:
            create_user(name, email, password)
        except sqlite3.IntegrityError:
            error = DUPLICATE_EMAIL_ERROR

    if error:
        return render_template("register.html", error=error, name=name, email=email)

    flash("Account created — please sign in.", "success")
    return redirect(url_for("login"))


@app.route("/login", methods=["GET", "POST"])
def login():
    if session.get("user_id"):
        return redirect(url_for("profile"))

    if request.method == "GET":
        return render_template("login.html")

    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")

    user = None
    if not email or not password:
        error = "Email and password are required."
    else:
        user = authenticate_user(email, password)
        error = None if user else "Invalid email or password."

    if error:
        return render_template("login.html", error=error, email=email)

    session.clear()
    session["user_id"] = user["id"]
    session["user_name"] = user["name"]
    return redirect(url_for("profile"))


@app.route("/terms")
def terms():
    return render_template("terms.html")


@app.route("/privacy")
def privacy():
    return render_template("privacy.html")


def build_user_card(user):
    """Return the profile card fields for a user row."""
    words = user["name"].split()
    initials = "".join(word[0] for word in (words[:1] + words[1:][-1:])).upper()
    joined = datetime.fromisoformat(user["created_at"])
    return {
        "name": user["name"],
        "initials": initials,
        "email": user["email"],
        "member_since": joined.strftime("%B %Y"),
    }


INVALID_DATE_ERROR = "Please enter valid dates."
DATE_ORDER_ERROR = "The start date must be on or before the end date."


def parse_date(value):
    """Return value as a zero-padded YYYY-MM-DD string, or None if invalid."""
    try:
        return datetime.strptime(value, "%Y-%m-%d").date().isoformat()
    except ValueError:
        return None


def read_date_range(args):
    """Return (date_from, date_to, error) from the query string.

    Blank dates count as not given. An invalid date comes back as None.
    """
    raw_from = args.get("from", "").strip()
    raw_to = args.get("to", "").strip()
    date_from = parse_date(raw_from)
    date_to = parse_date(raw_to)

    error = None
    if (raw_from and not date_from) or (raw_to and not date_to):
        error = INVALID_DATE_ERROR
    elif date_from and date_to and date_from > date_to:
        error = DATE_ORDER_ERROR
    return date_from, date_to, error


def build_quick_ranges(today):
    """Return the label and inclusive ISO dates of each quick range."""
    month_start = today.replace(day=1)
    # 32 days after the 1st is always in the next month.
    next_month_start = (month_start + timedelta(days=32)).replace(day=1)
    last_month_end = month_start - timedelta(days=1)
    ranges = [
        ("This month", month_start, next_month_start - timedelta(days=1)),
        ("Last month", last_month_end.replace(day=1), last_month_end),
        (
            "This year",
            today.replace(month=1, day=1),
            today.replace(month=12, day=31),
        ),
    ]
    quick_ranges = [
        {
            "label": label,
            "date_from": start.isoformat(),
            "date_to": end.isoformat(),
        }
        for label, start, end in ranges
    ]
    quick_ranges.append(
        {"label": "All time", "date_from": None, "date_to": None}
    )
    return quick_ranges


@app.route("/profile")
def profile():
    user_id = session.get("user_id")
    if not user_id:
        return redirect(url_for("login"))

    user = get_user_by_id(user_id)
    if user is None:
        # Clear first: /login sends anyone with a user_id straight back here.
        session.clear()
        return redirect(url_for("login"))

    date_from, date_to, error = read_date_range(request.args)
    # A bad range falls back to all-time data.
    bounds = {} if error else {"date_from": date_from, "date_to": date_to}

    stats = get_expense_stats(user_id, **bounds)
    transactions = get_recent_expenses(user_id, **bounds)
    categories = get_category_totals(user_id, **bounds)

    return render_template(
        "profile.html",
        user=build_user_card(user),
        stats=stats,
        transactions=transactions,
        categories=categories,
        date_from=date_from,
        date_to=date_to,
        error=error,
        quick_ranges=build_quick_ranges(date.today()),
    )


# ------------------------------------------------------------------ #
# Placeholder routes — students will implement these                  #
# ------------------------------------------------------------------ #

@app.route("/logout")
def logout():
    session.clear()
    flash("You have been signed out.", "success")
    return redirect(url_for("landing"))


@app.route("/expenses/add")
def add_expense():
    return "Add expense — coming in Step 7"


@app.route("/expenses/<int:id>/edit")
def edit_expense(id):
    return "Edit expense — coming in Step 8"


@app.route("/expenses/<int:id>/delete")
def delete_expense(id):
    return "Delete expense — coming in Step 9"


if __name__ == "__main__":
    app.run(debug=True, port=5001)
