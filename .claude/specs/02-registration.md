# Spec: Registration

## Overview

This step makes the existing registration page work. Right now `GET /register` shows the form, but the form posts to a route that does nothing. After this step, a visitor can submit their name, email and password. The server checks the input, hashes the password with werkzeug and stores the new user in the `users` table. It then sends them to the login page with a success message. Registration comes before login, logout and profile (Steps 3–4) because those steps need real user accounts in the database.

## Depends on

- **Step 1: Database Setup** (`.claude/specs/01-database-setup.md`): `get_db()`, `init_db()` and the `users` table with its `UNIQUE` constraint on `email`.

## Routes

- `GET /register`: renders the registration form (already exists, unchanged behaviour). Access: public.
- `POST /register`: checks the form and creates the user. On success it redirects to `login` with a flash message. On failure it renders `register.html` again with an `error` message and keeps the name and email the user typed. Access: public.

Both methods are handled by the existing `register()` view (`methods=["GET", "POST"]`). This is not a new function.

## Database changes

No database changes. The `users` table (`id`, `name`, `email UNIQUE NOT NULL`, `password_hash`, `created_at`) in `database/db.py` already has everything this step needs.

New helper functions in `database/db.py`:

- `get_user_by_email(email)`: returns the `sqlite3.Row` or `None`.
- `create_user(name, email, password)`: hashes the password with `generate_password_hash` and inserts the row with a parameterised query. Returns the new user id. Lets `sqlite3.IntegrityError` propagate if the email already exists, so the route can show a friendly error.

## Templates

- **Create:** none
- **Modify:**
  - `templates/register.html`:
    - change `action="/register"` to `action="{{ url_for('register') }}"`
    - fill the name and email inputs again from `name` / `email` context variables after a failed submit
    - add `minlength="8"` to the password input
  - `templates/login.html`: show flashed messages (for example "Account created — please sign in") above the form, using `get_flashed_messages()`.
  - `templates/base.html`: replace the hardcoded `/terms` and `/privacy` footer links with `url_for('terms')` / `url_for('privacy')`. This is required by the CLAUDE.md rule against hardcoded URLs.

## Files to change

- `app.py`:
  - set `app.secret_key` (needed for `flash`)
  - import `request`, `redirect`, `url_for` and `flash`
  - make `register()` accept `GET` and `POST`
  - check the form and call the DB helpers
- `database/db.py`: add `get_user_by_email()` and `create_user()`
- `templates/register.html`
- `templates/login.html`
- `templates/base.html`
- `static/css/style.css`: add a `.auth-success` flash style if one does not exist. Use the existing CSS variables.

## Files to create

- `tests/test_registration.py`: pytest tests for the GET and POST paths. Use a temporary database (monkeypatch `database.db.DB_PATH`) so tests never touch `expense_tracker.db`.

## New dependencies

No new dependencies. `werkzeug.security` and `pytest` cover everything this step needs. If `pytest` is not in `requirements.txt`, flag it to the user before adding it.

## Rules for implementation

- No SQLAlchemy or ORMs
- Parameterised queries only (`?` placeholders). Never use f-strings in SQL.
- Passwords hashed with werkzeug (`generate_password_hash`). Never store or log the plain-text password.
- Use CSS variables. Never hardcode hex values.
- All templates extend `base.html`
- All DB access goes in `database/db.py`. The route only calls helpers.
- Use `url_for()` for every internal link and form action
- Do not implement login, logout, sessions or profile. Those are Steps 3–4.
- Server-side checks, run in this order, first failure wins:
  1. All fields are present after `.strip()` (do not strip the password)
  2. Email contains `@` and is lowercased before it is stored or looked up
  3. Password is at least 8 characters
  4. Email is not already registered. Check with `get_user_by_email`, and also catch `sqlite3.IntegrityError`.
- Error messages should be short and plain (for example "An account with that email already exists.")
- After a failed submit, show the form again with status 200 and keep the name and email the user typed, but never the password
- On success, use `redirect(url_for('login'))`. This is the Post/Redirect/Get pattern.

## Definition of done

- [ ] `python app.py` starts on port 5001 without errors
- [ ] Visiting `/register` shows the form (no change from before)
- [ ] Submitting valid details redirects to `/login` and shows a "Account created" success message
- [ ] A new row appears in `users` with a lowercased email and a `password_hash` that starts with a werkzeug hash prefix (for example `scrypt:` or `pbkdf2:`), not the plain-text password
- [ ] Registering again with the same email (in any letter case) shows the form again with "An account with that email already exists." and creates no new row
- [ ] Submitting with an empty name, email or password shows the form again with an error
- [ ] Submitting a password shorter than 8 characters shows the form again with an error
- [ ] After any error, the name and email fields keep what the user typed and the password field is empty
- [ ] The form `action` and the footer Terms/Privacy links are built with `url_for()`. A search of the templates finds no hardcoded internal URLs.
- [ ] `pytest` passes, including the new `tests/test_registration.py`
