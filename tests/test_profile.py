import re
from pathlib import Path

import pytest
from flask import render_template

import database.db as db
from app import build_user_card

ROOT = Path(__file__).resolve().parent.parent
HEX_COLOUR = re.compile(r"#[0-9a-fA-F]{3,8}\b")


# (amount, category, date, description), deliberately not in date order.
SAMPLE_EXPENSES = [
    (12.50, "Food", "2026-12-01", "Lunch at cafe"),
    (64.30, "Food", "2026-12-25", "Weekly groceries"),
    (45.00, "Transport", "2026-12-03", "Monthly metro top-up"),
    (120.00, "Bills", "2026-12-05", "Electricity bill"),
    (30.00, "Health", "2026-12-08", "Pharmacy"),
    (15.99, "Entertainment", "2026-12-12", "Movie tickets"),
    (89.90, "Shopping", "2026-12-16", "New shoes"),
    (8.75, "Other", "2026-12-20", "Gift wrap"),
]


def add_expenses(user_id, expenses):
    conn = db.get_db()
    try:
        conn.executemany(
            "INSERT INTO expenses (user_id, amount, category, date, description) "
            "VALUES (?, ?, ?, ?, ?)",
            [(user_id, *expense) for expense in expenses],
        )
        conn.commit()
    finally:
        conn.close()


def run_sql(sql, params=()):
    conn = db.get_db()
    try:
        conn.execute(sql, params)
        conn.commit()
    finally:
        conn.close()


def sign_in(client, email="alice@example.com"):
    client.post("/login", data={"email": email, "password": "secret123"})


def get_profile(client):
    resp = client.get("/profile")
    assert resp.status_code == 200
    return resp.get_data(as_text=True)


def stat_values(html):
    return re.findall(r'class="profile-stat-value">([^<]+)<', html)


def category_names(html):
    return re.findall(r'class="category-name">([^<]+)<', html)


@pytest.fixture
def alice(client):
    """Id of a signed-in user with no expenses, who joined in March 2025."""
    user_id = db.create_user("Alice Mary Smith", "alice@example.com", "secret123")
    run_sql(
        "UPDATE users SET created_at = ? WHERE id = ?",
        ("2025-03-14 09:30:00", user_id),
    )
    sign_in(client)
    return user_id


@pytest.fixture
def profile_html(client, alice):
    """Body of /profile as seen by a signed-in user with expenses."""
    add_expenses(alice, SAMPLE_EXPENSES)
    return get_profile(client)


def render_profile(app, **overrides):
    """Render the template directly, for data that is awkward to produce through the route."""
    context = {
        "user": {
            "name": "Alice", "initials": "A", "email": "alice@example.com",
            "member_since": "December 2026",
        },
        "stats": {"total_spent": 0, "transaction_count": 0, "top_category": None},
        "transactions": [],
        "categories": [],
        "date_from": None,
        "date_to": None,
        "error": None,
        "quick_ranges": [],
    }
    with app.test_request_context():
        return render_template("profile.html", **(context | overrides))


def test_signed_out_redirects_to_login(client):
    resp = client.get("/profile")
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/login")


def test_stub_text_is_gone(profile_html):
    assert "coming in Step 4" not in profile_html


def test_user_card(profile_html):
    assert '<h1 class="profile-name">Alice Mary Smith</h1>' in profile_html
    assert 'aria-hidden="true">AS</div>' in profile_html
    assert "alice@example.com" in profile_html
    assert "Member since March 2025" in profile_html
    assert "Demo User" not in profile_html


@pytest.mark.parametrize(
    ("name", "initials"),
    [
        ("alice", "A"),
        ("Alice Smith", "AS"),
        ("alice mary smith", "AS"),
        ("Alice  Smith", "AS"),
    ],
)
def test_initials(name, initials):
    user = {
        "name": name, "email": "a@example.com", "created_at": "2025-03-14 09:30:00",
    }
    assert build_user_card(user)["initials"] == initials


def test_summary_stats(profile_html):
    assert stat_values(profile_html) == ["₹386.44", "8", "Bills"]


def test_figures_agree(profile_html):
    """Table rows and category totals both add up to the total spent."""
    rows = re.findall(r'<td class="profile-amount">₹([\d,.]+)<', profile_html)
    totals = re.findall(r'class="category-total">₹([\d,.]+)<', profile_html)
    assert len(rows) == 8
    assert len(totals) == 7
    for amounts in (rows, totals):
        total = sum(float(amount.replace(",", "")) for amount in amounts)
        assert total == pytest.approx(386.44)


def test_transaction_row_content(profile_html):
    assert '<td class="profile-date">2026-12-25</td>' in profile_html
    assert "<td>Weekly groceries</td>" in profile_html


def test_transactions_newest_first(client, alice):
    add_expenses(alice, SAMPLE_EXPENSES)
    add_expenses(alice, [(5.00, "Food", "2026-12-25", "Same day, added later")])
    html = get_profile(client)
    dates = re.findall(r'class="profile-date">([^<]+)<', html)
    assert dates == sorted(dates, reverse=True)
    assert html.index("Same day, added later") < html.index("Weekly groceries")


def test_table_is_limited_but_totals_are_not(client, alice):
    add_expenses(
        alice,
        [(10.00, "Food", f"2026-11-{day:02d}", f"Meal {day:02d}")
         for day in range(1, 13)],
    )
    html = get_profile(client)
    meals = re.findall(r"<td>(Meal \d\d)</td>", html)
    assert meals == [f"Meal {day:02d}" for day in range(12, 2, -1)]
    assert stat_values(html) == ["₹120.00", "12", "Food"]
    assert 'class="category-total">₹120.00<' in html


def test_category_names(profile_html):
    assert category_names(profile_html) == [
        "Bills", "Shopping", "Food", "Transport", "Health", "Entertainment", "Other",
    ]


def test_tied_categories_sort_by_name(client, alice):
    """0.1 + 0.2 is slightly over 0.3 as a float, which must not break the tie."""
    add_expenses(alice, [
        (0.10, "Transport", "2026-12-01", None),
        (0.20, "Transport", "2026-12-02", None),
        (0.30, "Bills", "2026-12-03", None),
    ])
    html = get_profile(client)
    assert category_names(html) == ["Bills", "Transport"]
    assert stat_values(html)[2] == "Bills"


def test_new_user_sees_empty_page(client, alice):
    html = get_profile(client)
    assert stat_values(html) == ["₹0.00", "0", "—"]
    assert "No transactions yet. Your expenses will appear here." in html
    assert "No spending to break down yet." in html


def test_users_only_see_their_own_expenses(client, alice):
    add_expenses(alice, [(10.00, "Food", "2026-12-01", "Alice lunch")])
    bob = db.create_user("Bob", "bob@example.com", "secret123")
    add_expenses(bob, [(99.00, "Bills", "2026-12-02", "Bob power bill")])

    html = get_profile(client)
    assert stat_values(html) == ["₹10.00", "1", "Food"]
    assert category_names(html) == ["Food"]
    assert "Bob power bill" not in html

    client.get("/logout")
    sign_in(client, "bob@example.com")
    html = get_profile(client)
    assert stat_values(html) == ["₹99.00", "1", "Bills"]
    assert category_names(html) == ["Bills"]
    assert "Alice lunch" not in html


def test_user_id_in_url_is_ignored(client, alice):
    bob = db.create_user("Bob", "bob@example.com", "secret123")
    add_expenses(bob, [(99.00, "Bills", "2026-12-02", "Bob power bill")])
    resp = client.get("/profile", query_string={"user_id": bob, "id": bob})
    html = resp.get_data(as_text=True)
    assert "alice@example.com" in html
    assert "bob@example.com" not in html
    assert "Bob power bill" not in html


def test_deleted_user_is_signed_out(client, alice):
    run_sql("DELETE FROM users WHERE id = ?", (alice,))
    resp = client.get("/profile")
    assert resp.status_code == 302
    assert resp.headers["Location"].endswith("/login")
    with client.session_transaction() as sess:
        assert "user_id" not in sess
    assert client.get("/login").status_code == 200


def test_user_lookup_omits_password_hash(app):
    user_id = db.create_user("Alice", "alice@example.com", "secret123")
    assert "password_hash" not in db.get_user_by_id(user_id).keys()


def test_empty_states(app):
    html = render_profile(app)
    assert "No transactions yet. Your expenses will appear here." in html
    assert "No spending to break down yet." in html
    assert '<dd class="profile-stat-value">—</dd>' in html
    assert "<table" not in html
    assert "<progress" not in html
    assert "None" not in html


def test_missing_description(app):
    transaction = {
        "date": "2026-12-25", "description": None, "category": "Food", "amount": 5.0,
    }
    html = render_profile(app, transactions=[transaction])
    assert "<td>—</td>" in html
    assert "<td>None</td>" not in html


def test_page_stylesheet_is_linked(profile_html):
    assert 'href="/static/css/profile.css"' in profile_html


def test_css_variables_are_defined():
    """Every variable profile.css uses exists in style.css or profile.css."""
    page_css = (ROOT / "static/css/profile.css").read_text()
    all_css = page_css + (ROOT / "static/css/style.css").read_text()
    used = set(re.findall(r"var\((--[\w-]+)", page_css))
    defined = set(re.findall(r"(--[\w-]+)\s*:", all_css))
    assert used
    assert used <= defined


def test_every_category_class_is_styled(profile_html):
    css = (ROOT / "static/css/profile.css").read_text()
    used = set(re.findall(r"category-(?:badge|bar)--\w+", profile_html))
    assert len(used) == 14
    assert all(f".{name}" in css for name in used)


def test_navbar_shows_logged_in_state(profile_html):
    assert 'class="nav-user">Alice Mary Smith<' in profile_html
    assert 'href="/logout"' in profile_html


@pytest.mark.parametrize("path", ["templates/profile.html", "static/css/profile.css"])
def test_no_hardcoded_colours(path):
    assert not HEX_COLOUR.search((ROOT / path).read_text())


def test_no_inline_styles():
    template = (ROOT / "templates/profile.html").read_text()
    assert "style=" not in template
    assert "<style" not in template
