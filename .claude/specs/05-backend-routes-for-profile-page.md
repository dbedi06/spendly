# Spec: Backend Routes for Profile Page

## Overview

This step connects the profile page to the database. Right now `GET /profile` shows the same hardcoded "Demo User", totals and transactions to everyone who signs in. After this step, each signed-in user sees their own name, email and join date, along with stats, recent transactions and a category breakdown worked out from their own rows in `expenses`. The page design from Step 4 stays the same. Only the source of the data changes. It comes before the add, edit and delete steps (7–9) so that changes made there show up on a page that reads real data.

## Depends on

- **Step 1: Database Setup** (`.claude/specs/01-database-setup.md`): `get_db()`, the `users` and `expenses` tables, and the seeded demo user with 8 expenses.
- **Step 2: Registration** (`.claude/specs/02-registration.md`): `create_user()`, which produces users with no expenses.
- **Step 3: Login and Logout** (`.claude/specs/03-login-and-logout.md`): `session["user_id"]` identifies the current user.
- **Step 4: Profile Page** (`.claude/specs/04-profile-page-design.md`): `profile.html`, including its empty states.

## Routes

No new routes.

Changed behaviour of an existing route:

- `GET /profile`: shows the signed-in user's own data from the database instead of hardcoded values. Access: logged-in. Signed-out visitors are still redirected to `/login`.

## Database changes

No database changes. The existing `users` and `expenses` columns cover everything on the page.

New helper functions in `database/db.py`:

- `get_user_by_id(user_id)`: returns the row with `id`, `name`, `email` and `created_at`, or `None`. Does not select `password_hash`.
- `get_expense_stats(user_id)`: returns a dict with `total_spent`, `transaction_count` and `top_category`, covering all of the user's expenses. With no expenses it returns `0`, `0` and `None`.
- `get_recent_expenses(user_id, limit=10)`: returns rows with `id`, `date`, `description`, `category` and `amount`, newest first.
- `get_category_totals(user_id)`: returns rows with `name` and `total`, one per category the user has spent in, highest total first.

## Templates

- **Create:** none
- **Modify:** none expected. The helpers and route supply the same variables that `profile.html` already uses: `user`, `stats`, `transactions` and `categories`.

## Files to change

- `app.py`: replace the hardcoded data in `profile()` with calls to the helpers, and add a small function that prepares the user card (`name`, `initials`, `email`, `member_since`)
- `database/db.py`: add the four helpers above
- `tests/test_profile.py`: replace the tests that expect hardcoded values. Keep the template, stylesheet and access tests.
- `CLAUDE.md`: update the `GET /profile` status to Step 5, and remove the outdated warning that `database/db.py` is empty

## Files to create

No new files.

## New dependencies

No new dependencies.

## Rules for implementation

- No SQLAlchemy or ORMs
- Parameterised queries only (`?` placeholders). Never use f-strings in SQL.
- Passwords hashed with werkzeug (no changes to auth in this step)
- Use CSS variables. Never hardcode hex values.
- All templates extend `base.html`
- All DB access goes in `database/db.py`. The route only calls helpers.
- Every expense query filters by `user_id`. The id comes only from `session["user_id"]`, never from the URL, query string or form.
- Do totals, counts and grouping in SQL (`SUM`, `COUNT`, `GROUP BY`), not in Python loops
- Close every connection in a `finally` block, like the existing helpers
- Sort recent transactions by `date DESC, id DESC`, so expenses on the same day have a stable order
- Sort categories by total descending, then by name. `top_category` follows the same order, so it always matches the first row of the breakdown.
- "Total spent", "Transactions" and the category breakdown cover all expenses. Only the transactions table is limited to 10 rows.
- `initials`: the first letter of the first and last words of the name, in upper case. A one-word name gives one letter.
- `member_since`: `created_at` shown as month and year, for example "December 2026"
- If the session's user no longer exists in the database, call `session.clear()` and redirect to `url_for("login")`. Clearing first matters, because `/login` sends anyone with a `user_id` back to `/profile` and would cause a redirect loop.
- Do not implement add, edit or delete, and do not add date filters or pagination
- Tests use the `app` / `client` fixtures in `conftest.py`, so they never touch `expense_tracker.db`. That database starts empty, so tests insert their own expenses.

## Definition of done

- [ ] `python app.py` starts on port 5001 without errors
- [ ] Visiting `/profile` while signed out redirects to `/login`
- [ ] Signing in on a freshly seeded database as `demo@spendly.com` / `demo123` shows "Demo User", ₹386.44 total spent, 8 transactions and "Bills" as the top category
- [ ] Signing in as a different user shows that user's name, initials, email and join month
- [ ] A newly registered user sees ₹0.00, 0 transactions, "—" as the top category, and both empty-state messages
- [ ] With two users who both have expenses, neither sees the other's transactions or totals
- [ ] Adding a row to `expenses` directly in SQLite and refreshing the page updates the stats, table and breakdown
- [ ] A user with more than 10 expenses sees only the 10 newest in the table, while the stats and breakdown still count all of them
- [ ] Transactions are listed newest first, and categories are listed highest total first
- [ ] The top category always matches the first row of the category breakdown
- [ ] If a signed-in user's row is deleted, visiting `/profile` leads to the login form with no redirect loop or error page
- [ ] No hardcoded user, stats, transaction or category data remains in `app.py`
- [ ] `pytest` passes, including the updated `tests/test_profile.py`
