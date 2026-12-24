# Spec: Login and Logout

## Overview

This step makes sign-in and sign-out work. Right now `GET /login` shows the form, but the form posts to a route that only accepts `GET`, and `/logout` returns a placeholder string. After this step, a registered user can submit their email and password. The server looks up the user, checks the password hash with werkzeug and stores the user's id and name in the Flask `session`. Then it sends them to the profile page. Visiting `/logout` clears the session and sends them back to the landing page with a message. The navbar shows "Sign in" / "Get started" to visitors and the user's name plus "Sign out" to signed-in users. Login comes before profile (Step 4) and the expense steps (7–9) because those pages need to know who the current user is.

## Depends on

- **Step 1: Database Setup** (`.claude/specs/01-database-setup.md`): `get_db()` and the `users` table. The seeded demo user is `demo@spendly.com` / `demo123`.
- **Step 2: Registration** (`.claude/specs/02-registration.md`): `get_user_by_email()`, `app.secret_key`, flash message rendering in `login.html`, and the `.auth-success` / `.auth-error` styles.

## Routes

- `GET /login`: renders the sign-in form (already exists, unchanged behaviour). Access: public.
- `POST /login`: checks the email and password. On success it clears the session, stores `user_id` and `user_name` in it, and redirects to `profile`. On failure it renders `login.html` again with an `error` message and keeps the email the user typed. Access: public.
- `GET /logout`: clears the session, flashes "You have been signed out.", and redirects to `landing`. Replaces the Step 3 stub. Access: public (works whether or not someone is signed in).

`GET` and `POST /login` are both handled by the existing `login()` view (`methods=["GET", "POST"]`). This is not a new function.

## Database changes

No database changes. The `users` table already has `email` and `password_hash`.

New helper function in `database/db.py`:

- `authenticate_user(email, password)`: looks up the user with `get_user_by_email(email)` and checks the password with `werkzeug.security.check_password_hash`. Returns the `sqlite3.Row` if both match, otherwise `None`. Never says which part was wrong.

## Templates

- **Create:** none
- **Modify:**
  - `templates/login.html`: fill the email input again from an `email` context variable after a failed submit. The password field stays empty.
  - `templates/base.html`: in `.nav-links`, if `session.user_id` is set, show the user's name (`session.user_name`) and a "Sign out" link to `url_for('logout')`. Otherwise show the current "Sign in" and "Get started" links.
  - `templates/landing.html`: show flashed messages (for example "You have been signed out.") using `get_flashed_messages(with_categories=true)`, with the same markup pattern as `login.html`. If flash display fits better in `base.html` for every page, move it there instead and remove the copy from `login.html`. Do not show the same message twice.

## Files to change

- `app.py`:
  - import `session`
  - import `authenticate_user` from `database.db`
  - make `login()` accept `GET` and `POST`
  - replace the `logout()` stub with a working view
- `database/db.py`: add `authenticate_user()` and import `check_password_hash`
- `templates/login.html`
- `templates/base.html`
- `templates/landing.html` (only if flash messages are not moved to `base.html`)
- `static/css/style.css`: add a small style for the signed-in user's name in the navbar (for example `.nav-user`). Use the existing CSS variables.

## Files to create

- `tests/test_login_logout.py`: pytest tests for `GET /login`, `POST /login` (success and every failure path), `GET /logout`, and the navbar state. Use the existing `app` / `client` fixtures in the root `conftest.py`, which point `database.db.DB_PATH` at a temporary database. Create test users with `create_user()`.

## New dependencies

No new dependencies. `flask.session` and `werkzeug.security.check_password_hash` cover everything this step needs.

## Rules for implementation

- No SQLAlchemy or ORMs
- Parameterised queries only (`?` placeholders). Never use f-strings in SQL.
- Passwords hashed with werkzeug. Check them with `check_password_hash` only. Never compare plain text, and never store or log the plain-text password.
- Use CSS variables. Never hardcode hex values.
- All templates extend `base.html`
- All DB access goes in `database/db.py`. The route only calls helpers.
- Use `url_for()` for every internal link, form action and redirect
- Do not implement the profile page. `profile()` stays a stub until Step 4. Redirecting to it after login is expected.
- Do not add login-required protection to other routes. That belongs to the steps that implement those pages.
- Server-side checks for `POST /login`, in this order, first failure wins:
  1. Email and password are both present. Strip and lowercase the email. Do not strip the password. Error: "Email and password are required."
  2. `authenticate_user(email, password)` returns a user. Error: "Invalid email or password." Use the same message whether the email is unknown or the password is wrong, so the form does not reveal which emails are registered.
- After a failed submit, show the form again with status 200 and keep the email the user typed, but never the password
- On success, call `session.clear()` before setting `session["user_id"]` and `session["user_name"]`. This stops an old session from carrying over.
- On success, use `redirect(url_for('profile'))`. This is the Post/Redirect/Get pattern.
- `logout()` calls `session.clear()`, flashes a `success` message and redirects to `url_for('landing')`. It must never return a raw string.
- Store only the id and name in the session. Never store the password hash or the full user row.
- `/login` and `/register` are for signed-out visitors only. If `session["user_id"]` is set, both `GET` and `POST` redirect to `url_for('profile')` without processing the form.

## Definition of done

- [ ] `python app.py` starts on port 5001 without errors
- [ ] Visiting `/login` shows the form (no change from before)
- [ ] Signing in as `demo@spendly.com` / `demo123` redirects to `/profile`
- [ ] Signing in works with the email in any letter case (for example `Demo@Spendly.com`)
- [ ] After signing in, the navbar shows the user's name and a "Sign out" link, and no longer shows "Sign in" / "Get started"
- [ ] A wrong password shows the form again with "Invalid email or password.", and the email field keeps what the user typed
- [ ] An unregistered email shows the same "Invalid email or password." message
- [ ] Submitting with an empty email or password shows the form again with "Email and password are required."
- [ ] The password field is always empty after a failed submit
- [ ] A user who registers through `/register` can then sign in with the same details
- [ ] Clicking "Sign out" redirects to `/`, shows "You have been signed out.", and the navbar shows "Sign in" / "Get started" again
- [ ] While signed in, visiting or posting to `/login` or `/register` redirects to `/profile`, and no account is created
- [ ] Visiting `/logout` when not signed in still redirects to `/` without an error
- [ ] The session holds only `user_id` and `user_name` after login (checked in tests with `client.session_transaction()`)
- [ ] The login form `action` and the "Sign out" link are built with `url_for()`. A search of the templates finds no hardcoded internal URLs.
- [ ] `pytest` passes, including the existing `tests/test_registration.py` and the new `tests/test_login_logout.py`
