import re
from pathlib import Path

import pytest
from flask import render_template

import database.db as db

ROOT = Path(__file__).resolve().parent.parent
HEX_COLOUR = re.compile(r"#[0-9a-fA-F]{3,8}\b")


@pytest.fixture
def profile_html(client):
    """Body of /profile as seen by a signed-in user."""
    db.create_user("Alice", "alice@example.com", "secret123")
    client.post(
        "/login", data={"email": "alice@example.com", "password": "secret123"}
    )
    resp = client.get("/profile")
    assert resp.status_code == 200
    return resp.get_data(as_text=True)


def render_profile(app, **overrides):
    """Render the template directly, for data the hardcoded route never sends."""
    context = {
        "user": {
            "name": "Alice", "initials": "A", "email": "alice@example.com",
            "member_since": "December 2026",
        },
        "stats": {"total_spent": 0, "transaction_count": 0, "top_category": None},
        "transactions": [],
        "categories": [],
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
    assert "Demo User" in profile_html
    assert "demo@spendly.com" in profile_html
    assert "Member since December 2026" in profile_html


def test_summary_stats(profile_html):
    values = re.findall(r'class="profile-stat-value">([^<]+)<', profile_html)
    assert values == ["₹386.44", "8", "Bills"]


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


def test_category_names(profile_html):
    names = re.findall(r'class="category-name">([^<]+)<', profile_html)
    assert names == [
        "Bills", "Shopping", "Food", "Transport", "Health", "Entertainment", "Other",
    ]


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
    assert 'class="nav-user">Alice<' in profile_html
    assert 'href="/logout"' in profile_html


@pytest.mark.parametrize("path", ["templates/profile.html", "static/css/profile.css"])
def test_no_hardcoded_colours(path):
    assert not HEX_COLOUR.search((ROOT / path).read_text())


def test_no_inline_styles():
    template = (ROOT / "templates/profile.html").read_text()
    assert "style=" not in template
    assert "<style" not in template
