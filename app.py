import os
import sqlite3

from flask import Flask, flash, redirect, render_template, request, session, url_for

from database.db import (
    authenticate_user,
    create_user,
    get_db,
    get_user_by_email,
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


@app.route("/profile")
def profile():
    if not session.get("user_id"):
        return redirect(url_for("login"))

    # Hardcoded until Step 5 connects the page to the database.
    user = {
        "name": "Demo User",
        "initials": "DU",
        "email": "demo@spendly.com",
        "member_since": "December 2026",
    }
    stats = {
        "total_spent": 386.44,
        "transaction_count": 8,
        "top_category": "Bills",
    }
    transactions = [
        {"date": "2026-12-25", "description": "Weekly groceries",
         "category": "Food", "amount": 64.30},
        {"date": "2026-12-20", "description": "Gift wrap",
         "category": "Other", "amount": 8.75},
        {"date": "2026-12-16", "description": "New shoes",
         "category": "Shopping", "amount": 89.90},
        {"date": "2026-12-12", "description": "Movie tickets",
         "category": "Entertainment", "amount": 15.99},
        {"date": "2026-12-08", "description": "Pharmacy",
         "category": "Health", "amount": 30.00},
        {"date": "2026-12-05", "description": "Electricity bill",
         "category": "Bills", "amount": 120.00},
        {"date": "2026-12-03", "description": "Monthly metro top-up",
         "category": "Transport", "amount": 45.00},
        {"date": "2026-12-01", "description": "Lunch at cafe",
         "category": "Food", "amount": 12.50},
    ]
    categories = [
        {"name": "Bills", "total": 120.00},
        {"name": "Shopping", "total": 89.90},
        {"name": "Food", "total": 76.80},
        {"name": "Transport", "total": 45.00},
        {"name": "Health", "total": 30.00},
        {"name": "Entertainment", "total": 15.99},
        {"name": "Other", "total": 8.75},
    ]
    return render_template(
        "profile.html",
        user=user,
        stats=stats,
        transactions=transactions,
        categories=categories,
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
