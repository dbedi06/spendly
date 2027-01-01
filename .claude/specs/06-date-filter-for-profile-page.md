# Spec: Date Filter for Profile Page

## Overview

This step lets a signed-in user narrow the profile page to a date range. Right now `/profile` always covers every expense the user has ever recorded, so there is no way to answer "what did I spend last month?". After this step, a filter bar above the stats offers quick ranges (This month, Last month, This year, All time) and a custom From / To form. The chosen range applies to the stats, the transactions table and the category breakdown together, so the figures always agree. The range lives in the URL query string, so a filtered page can be refreshed or bookmarked. It builds on the real queries from Step 5 and comes before the add, edit and delete steps (7–9), which will add the data that makes filtering useful.

## Depends on

- **Step 1: Database Setup** (`.claude/specs/01-database-setup.md`): `expenses.date` is stored as `YYYY-MM-DD` text, so plain string comparison sorts and filters correctly.
- **Step 3: Login and Logout** (`.claude/specs/03-login-and-logout.md`): `session["user_id"]` identifies the current user.
- **Step 4: Profile Page** (`.claude/specs/04-profile-page-design.md`): the `profile.html` layout and `profile.css`.
- **Step 5: Backend Routes for Profile Page** (`.claude/specs/05-backend-routes-for-profile-page.md`): `get_expense_stats()`, `get_recent_expenses()` and `get_category_totals()`.

## Routes

No new routes.

Changed behaviour of an existing route:

- `GET /profile`: accepts two optional query parameters, `from` and `to`, both `YYYY-MM-DD` and both inclusive. Access: logged-in. Signed-out visitors are still redirected to `/login`.
  - Neither given: all time, exactly as today.
  - Only `from`: that date onwards.
  - Only `to`: everything up to and including that date.

## Database changes

No database changes. No new tables, columns or constraints.

Changed helper functions in `database/db.py`. Each gains two optional arguments that default to `None`, meaning no limit on that side, so existing calls keep working:

- `get_expense_stats(user_id, date_from=None, date_to=None)`
- `get_recent_expenses(user_id, limit=10, date_from=None, date_to=None)`
- `get_category_totals(user_id, date_from=None, date_to=None)`

## Templates

- **Create:** none
- **Modify:**
  - `templates/profile.html`:
    - add a filter bar between the user card and the stats, containing the four quick-range links and a `GET` form with labelled From and To date inputs (`type="date"`) and an "Apply" button
    - mark the quick range that matches the current dates with `aria-current="true"` and a visible active style
    - fill the date inputs with the current range
    - show the error message, when there is one, in the filter bar with `role="alert"`
    - when a filter is active and nothing matches, show "No transactions in this date range." and "No spending in this date range." Keep the current empty messages for the unfiltered page.

## Files to change

- `app.py`: read and check the query parameters in small helper functions, build the quick ranges, and pass the range to the three DB helpers
- `database/db.py`: add the date arguments to the three helpers
- `templates/profile.html`: the filter bar and filtered empty messages
- `static/css/profile.css`: filter bar styles, including the small-screen layout
- `tests/test_profile.py`: add the new template variables to the `render_profile()` helper's context
- `CLAUDE.md`: update the `GET /profile` status to mention the Step 6 date filter

## Files to create

- `tests/test_06-date-filter-for-profile-page.py`: all date filter tests

## New dependencies

No new dependencies. `datetime` from the standard library covers all date handling.

## Rules for implementation

- No SQLAlchemy or ORMs
- Parameterised queries only (`?` placeholders). Never use f-strings in SQL. Handle the optional dates with fixed SQL such as `(? IS NULL OR date >= ?)`, not by building the query from pieces of user input.
- Passwords hashed with werkzeug (no changes to auth in this step)
- Use CSS variables. Never hardcode hex values.
- All templates extend `base.html`
- No inline styles and no `<style>` tags
- All DB access goes in `database/db.py`. The route only calls helpers.
- Every expense query still filters by `user_id`, which comes only from the session
- Filter in SQL, not in Python loops, and pass the same range to all three helpers
- Filter on `expenses.date` (when the money was spent), never on `created_at`
- Treat a blank parameter (`?from=&to=`) as not given, because submitting the form with empty inputs sends blanks
- Parse dates with `datetime.strptime(value, "%Y-%m-%d")` and pass `.date().isoformat()` to the DB. This turns input like `2026-1-5` into `2026-01-05`, which text comparison needs.
- Error handling: return status 200, show the message, and fall back to all-time data. Never return an error page for bad dates. First failure wins:
  1. Either date is not a real date: "Please enter valid dates." If the other date is valid, keep it in its input and clear the invalid one.
  2. `from` is later than `to`: "The start date must be on or before the end date." Keep both dates in the inputs so the user can fix them.
- When there is an error, no quick range is marked active
- Quick ranges are plain links built with `url_for('profile', **{'from': ..., 'to': ...})`, because `from` is a reserved word in Python:
  - This month: first to last day of the current month
  - Last month: first to last day of the previous month. In January this is December of the previous year.
  - This year: 1 January to 31 December
  - All time: `url_for('profile')` with no parameters
- The function that builds the quick ranges takes today's date as an argument, so tests can check January and February without changing the clock
- The filter must work with JavaScript turned off. Do not add any JavaScript.
- The transactions table keeps its 10-row limit within the range. Stats and the breakdown cover every expense in the range.
- Do not store the range in the session or the database
- Do not implement add, edit or delete, and do not add pagination or category filters
- Tests use the `app` / `client` fixtures in `conftest.py`, so they never touch `expense_tracker.db`

## Definition of done

The demo figures below assume a freshly seeded database. Its expenses all fall in the month it was seeded, called "the seeded month" here.

- [ ] `python app.py` starts on port 5001 without errors
- [ ] Visiting `/profile` with no parameters shows the same figures as before, with "All time" marked active
- [ ] As the demo user, filtering from the 5th to the 16th of the seeded month shows ₹255.89 total spent, 4 transactions and "Bills" as the top category
- [ ] That range includes the expenses dated exactly on the 5th and the 16th
- [ ] The table and category breakdown show only expenses in the range, and the category totals add up to the total spent
- [ ] Setting only From, or only To, filters on that side only
- [ ] Each quick range shows the right expenses, fills in the date inputs and is marked active
- [ ] "Last month" works in January (previous December) and in March (28 or 29 February)
- [ ] After applying a custom range, the date inputs keep the chosen dates, and refreshing the page keeps the filter
- [ ] Submitting the form with both inputs empty shows all expenses with no error
- [ ] A range with no expenses shows ₹0.00, 0 transactions, "—" as the top category, and both "in this date range" messages
- [ ] A new user with no expenses and no filter still sees the original empty messages
- [ ] `/profile?from=abc` and `/profile?from=2026-02-30` show "Please enter valid dates." with all-time data and status 200
- [ ] A From date later than the To date shows "The start date must be on or before the end date." with all-time data, and both inputs keep their dates
- [ ] A range with more than 10 expenses lists the 10 newest, while the stats and breakdown count all of them
- [ ] With two users who both have expenses in the range, neither sees the other's data
- [ ] Visiting `/profile?from=2026-01-01` while signed out redirects to `/login`
- [ ] The filter bar can be used with the keyboard alone, and fits a 375px-wide screen without sideways scrolling
- [ ] No hex colour values appear in `profile.html` or `profile.css`
- [ ] `pytest` passes, including the new `tests/test_06-date-filter-for-profile-page.py`
