"""Tests for the profile page date filter.

Spec: .claude/specs/06-date-filter-for-profile-page.md

Every test runs against the empty temporary database from conftest.py and uses
fixed dates. Tests of the quick ranges replace "today" inside the app module.
"""

import re
from datetime import date
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest

import app as app_module
import database.db as db

INVALID_MSG = "Please enter valid dates."
ORDER_MSG = "The start date must be on or before the end date."
NO_TX_IN_RANGE = "No transactions in this date range."
NO_SPEND_IN_RANGE = "No spending in this date range."
NO_TX_YET = "No transactions yet. Your expenses will appear here."
NO_SPEND_YET = "No spending to break down yet."

QUICK_LABELS = ("This month", "Last month", "This year", "All time")
PASSWORD = "password123"

# A fixed-month copy of the demo expenses: (amount, category, day, description).
DEMO_EXPENSES = [
    (12.50, "Food", 1, "Lunch at cafe"),
    (45.00, "Transport", 3, "Monthly metro top-up"),
    (120.00, "Bills", 5, "Electricity bill"),
    (30.00, "Health", 8, "Pharmacy"),
    (15.99, "Entertainment", 12, "Movie tickets"),
    (89.90, "Shopping", 16, "New shoes"),
    (8.75, "Other", 20, "Gift wrap"),
    (64.30, "Food", 25, "Weekly groceries"),
]
ALL_DEMO_NAMES = [row[3] for row in reversed(DEMO_EXPENSES)]


# ------------------------------------------------------------------ #
# Page parsing                                                        #
# ------------------------------------------------------------------ #

class ProfilePage(HTMLParser):
    """Collect the parts of the profile page that the spec talks about."""

    def __init__(self, html):
        super().__init__(convert_charrefs=True)
        self.html = html
        self.links = []
        self.inputs = {}
        self.labels = {}
        self.forms = []
        self.buttons = []
        self.alerts = []
        self.stats = {}
        self.rows = []
        self.category_names = []
        self.category_totals = []
        self._captures = []  # [tag, depth, text_parts, on_done]
        self._term = None
        self._row = None
        self.feed(html)
        self.close()

    def _capture(self, tag, on_done):
        self._captures.append([tag, 0, [], on_done])

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        for capture in self._captures:
            if capture[0] == tag:
                capture[1] += 1

        classes = (attrs.get("class") or "").split()
        if attrs.get("role") == "alert":
            self._capture(tag, self.alerts.append)
        if tag == "a":
            link = {"attrs": attrs}
            self.links.append(link)
            self._capture(tag, lambda text, link=link: link.update(text=text))
        elif tag == "input":
            self.inputs[attrs.get("name")] = attrs
        elif tag == "label":
            target = attrs.get("for")
            self._capture(tag, lambda text: self.labels.update({target: text}))
        elif tag == "form":
            self.forms.append(attrs)
        elif tag == "button":
            button = {"attrs": attrs}
            self.buttons.append(button)
            self._capture(tag, lambda text: button.update(text=text))
        elif tag == "dt":
            self._capture(tag, lambda text: setattr(self, "_term", text))
        elif tag == "dd":
            self._capture(
                tag, lambda text: self.stats.update({self._term: text})
            )
        elif tag == "tr":
            self._row = []
        elif tag == "td" and self._row is not None:
            self._capture(tag, self._row.append)
        elif "category-name" in classes:
            self._capture(tag, self.category_names.append)
        elif "category-total" in classes:
            self._capture(tag, self.category_totals.append)

    def handle_data(self, data):
        for capture in self._captures:
            capture[2].append(data)

    def handle_endtag(self, tag):
        for capture in list(reversed(self._captures)):
            if capture[0] != tag:
                continue
            if capture[1]:
                capture[1] -= 1
                continue
            self._captures.remove(capture)
            capture[3](" ".join("".join(capture[2]).split()))
        if tag == "tr" and self._row is not None:
            if self._row:
                self.rows.append(self._row)
            self._row = None

    # -- convenience accessors ------------------------------------- #

    @property
    def total(self):
        return self.stats["Total spent"]

    @property
    def count(self):
        return self.stats["Transactions"]

    @property
    def top(self):
        return self.stats["Top category"]

    @property
    def descriptions(self):
        return [row[1] for row in self.rows]

    @property
    def categories(self):
        return list(zip(self.category_names, self.category_totals))

    def quick_link(self, label):
        matches = [link for link in self.links if link.get("text") == label]
        assert len(matches) == 1, f"Expected exactly one '{label}' link"
        return matches[0]["attrs"]

    def quick_query(self, label):
        url = urlsplit(self.quick_link(label)["href"])
        assert url.path == "/profile", f"'{label}' should link to /profile"
        return {key: values[0] for key, values in parse_qs(url.query).items()}

    @property
    def active_ranges(self):
        return [
            label
            for label in QUICK_LABELS
            if self.quick_link(label).get("aria-current") == "true"
        ]

    @property
    def date_inputs(self):
        return tuple(
            self.inputs[name].get("value") or "" for name in ("from", "to")
        )


# ------------------------------------------------------------------ #
# Helpers and fixtures                                                #
# ------------------------------------------------------------------ #

def add_expense(user_id, day, amount=10.0, category="Food",
                description=None, created_at=None):
    conn = db.get_db()
    try:
        conn.execute(
            "INSERT INTO expenses "
            "(user_id, amount, category, date, description, created_at) "
            "VALUES (?, ?, ?, ?, ?, COALESCE(?, datetime('now')))",
            (user_id, amount, category, day, description or day, created_at),
        )
        conn.commit()
    finally:
        conn.close()


def add_demo_expenses(user_id, month="2026-03"):
    for amount, category, day, description in DEMO_EXPENSES:
        add_expense(
            user_id, f"{month}-{day:02d}", amount, category, description
        )


def snapshot():
    conn = db.get_db()
    try:
        return (
            [tuple(r) for r in conn.execute("SELECT * FROM users ORDER BY id")],
            [tuple(r) for r in
             conn.execute("SELECT * FROM expenses ORDER BY id")],
        )
    finally:
        conn.close()


def get_page(client, url="/profile", **params):
    response = client.get(url, query_string=params or None)
    assert response.status_code == 200, f"Expected 200 for {url} {params}"
    return ProfilePage(response.get_data(as_text=True))


def set_today(monkeypatch, today):
    class FixedDate(date):
        @classmethod
        def today(cls):
            return cls(today.year, today.month, today.day)

    monkeypatch.setattr(app_module, "date", FixedDate)


def assert_demo_all_time(page):
    assert page.total == "₹386.44", "Expected the all-time total"
    assert page.count == "8", "Expected the all-time count"
    assert page.top == "Bills", "Expected the all-time top category"
    assert page.descriptions == ALL_DEMO_NAMES, "Expected every expense"


@pytest.fixture
def user_id(app):
    return db.create_user("Alice Example", "alice@example.com", PASSWORD)


@pytest.fixture
def auth_client(client, user_id):
    response = client.post(
        "/login",
        data={"email": "alice@example.com", "password": PASSWORD},
    )
    assert response.status_code == 302, "Login should succeed"
    return client


@pytest.fixture
def demo_client(auth_client, user_id):
    add_demo_expenses(user_id)
    return auth_client


# ------------------------------------------------------------------ #
# Access                                                              #
# ------------------------------------------------------------------ #

class TestAccess:
    @pytest.mark.parametrize("url", [
        "/profile",
        "/profile?from=2026-01-01",
        "/profile?to=2026-01-31",
        "/profile?from=2026-01-01&to=2026-01-31",
        "/profile?from=abc",
        "/profile?from=2026-02-01&to=2026-01-01",
    ])
    def test_profile_signed_out_redirects_to_login(self, client, url):
        response = client.get(url)

        assert response.status_code == 302, "Expected a redirect"
        assert urlsplit(response.headers["Location"]).path == "/login", (
            "Signed-out visitors should go to /login"
        )


# ------------------------------------------------------------------ #
# Filtering                                                           #
# ------------------------------------------------------------------ #

class TestFiltering:
    def test_profile_no_parameters_shows_all_time(self, demo_client):
        page = get_page(demo_client)

        assert_demo_all_time(page)
        assert page.active_ranges == ["All time"]
        assert page.date_inputs == ("", "")
        assert page.alerts == [], "No error expected"

    def test_profile_custom_range_filters_stats_table_and_breakdown(
        self, demo_client
    ):
        page = get_page(
            demo_client, **{"from": "2026-03-05", "to": "2026-03-16"}
        )

        assert page.total == "₹255.89"
        assert page.count == "4"
        assert page.top == "Bills"
        assert page.descriptions == [
            "New shoes", "Movie tickets", "Pharmacy", "Electricity bill",
        ], "Both boundary dates should be included, newest first"
        assert page.categories == [
            ("Bills", "₹120.00"),
            ("Shopping", "₹89.90"),
            ("Health", "₹30.00"),
            ("Entertainment", "₹15.99"),
        ]
        assert page.alerts == []

    def test_profile_seeded_demo_user_custom_range(self, client):
        db.seed_db()
        client.post(
            "/login", data={"email": "demo@spendly.com", "password": "demo123"}
        )
        month = get_page(client).rows[0][0][:7]

        page = get_page(
            client, **{"from": f"{month}-05", "to": f"{month}-16"}
        )

        assert (page.total, page.count, page.top) == ("₹255.89", "4", "Bills")

    def test_profile_from_only_includes_that_date_onwards(self, demo_client):
        page = get_page(demo_client, **{"from": "2026-03-16"})

        assert page.descriptions == [
            "Weekly groceries", "Gift wrap", "New shoes",
        ]
        assert page.total == "₹162.95"
        assert page.count == "3"
        assert page.date_inputs == ("2026-03-16", "")
        assert page.active_ranges == []

    def test_profile_to_only_includes_up_to_that_date(self, demo_client):
        page = get_page(demo_client, to="2026-03-05")

        assert page.descriptions == [
            "Electricity bill", "Monthly metro top-up", "Lunch at cafe",
        ]
        assert page.total == "₹177.50"
        assert page.count == "3"
        assert page.date_inputs == ("", "2026-03-05")
        assert page.active_ranges == []

    def test_profile_same_from_and_to_shows_that_single_day(
        self, demo_client
    ):
        page = get_page(
            demo_client, **{"from": "2026-03-08", "to": "2026-03-08"}
        )

        assert page.descriptions == ["Pharmacy"]
        assert page.total == "₹30.00"
        assert page.top == "Health"
        assert page.alerts == [], "Equal dates are a valid range"

    def test_profile_range_spanning_years_filters_correctly(
        self, auth_client, user_id
    ):
        for day in ("2025-11-30", "2025-12-01", "2026-01-31", "2026-02-01"):
            add_expense(user_id, day)

        page = get_page(
            auth_client, **{"from": "2025-12-01", "to": "2026-01-31"}
        )

        assert page.descriptions == ["2026-01-31", "2025-12-01"]
        assert page.count == "2"

    def test_profile_unpadded_dates_are_normalised(
        self, auth_client, user_id
    ):
        for day in ("2026-03-04", "2026-03-05", "2026-03-09",
                    "2026-03-10", "2026-03-25"):
            add_expense(user_id, day)

        page = get_page(auth_client, **{"from": "2026-3-5", "to": "2026-3-9"})

        assert page.descriptions == ["2026-03-09", "2026-03-05"]
        assert page.date_inputs == ("2026-03-05", "2026-03-09")
        assert page.alerts == []

    def test_profile_filters_on_expense_date_not_created_at(
        self, auth_client, user_id
    ):
        add_expense(user_id, "2026-03-10", description="Spent inside",
                    created_at="2025-01-01 12:00:00")
        add_expense(user_id, "2025-01-01", description="Created inside",
                    created_at="2026-03-10 12:00:00")

        page = get_page(
            auth_client, **{"from": "2026-03-01", "to": "2026-03-31"}
        )

        assert page.descriptions == ["Spent inside"]
        assert page.count == "1"

    @pytest.mark.parametrize("params", [
        {"from": "", "to": ""},
        {"from": ""},
        {"to": ""},
        {"from": "  ", "to": "  "},
    ])
    def test_profile_blank_parameters_show_all_time_without_error(
        self, demo_client, params
    ):
        page = get_page(demo_client, **params)

        assert_demo_all_time(page)
        assert page.alerts == []
        assert page.date_inputs == ("", "")
        assert page.active_ranges == ["All time"]

    def test_profile_blank_from_with_to_filters_on_to_only(
        self, demo_client
    ):
        page = get_page(demo_client, **{"from": "", "to": "2026-03-03"})

        assert page.descriptions == ["Monthly metro top-up", "Lunch at cafe"]
        assert page.alerts == []

    def test_profile_over_ten_in_range_limits_table_only(
        self, auth_client, user_id
    ):
        for day in range(1, 16):
            category = "Bills" if day <= 5 else "Food"
            amount = 100.0 if day <= 5 else 10.0
            add_expense(user_id, f"2026-03-{day:02d}", amount, category)
        add_expense(user_id, "2026-04-01", 999.0, "Shopping")

        page = get_page(
            auth_client, **{"from": "2026-03-01", "to": "2026-03-31"}
        )

        assert page.descriptions == [
            f"2026-03-{day:02d}" for day in range(15, 5, -1)
        ], "Table should hold the 10 newest in the range"
        assert page.count == "15"
        assert page.total == "₹600.00"
        assert page.top == "Bills", "Rows beyond the limit still count"
        assert page.categories == [("Bills", "₹500.00"), ("Food", "₹100.00")]

    def test_profile_range_with_no_matches_shows_range_empty_states(
        self, demo_client
    ):
        page = get_page(
            demo_client, **{"from": "2020-01-01", "to": "2020-01-31"}
        )

        assert page.total == "₹0.00"
        assert page.count == "0"
        assert page.top == "—"
        assert page.rows == []
        assert page.categories == []
        assert NO_TX_IN_RANGE in page.html
        assert NO_SPEND_IN_RANGE in page.html
        assert NO_TX_YET not in page.html
        assert NO_SPEND_YET not in page.html

    @pytest.mark.parametrize("params", [
        {},
        {"from": "", "to": ""},
        {"from": "abc"},
        {"from": "2026-03-02", "to": "2026-03-01"},
    ])
    def test_profile_new_user_without_active_filter_shows_original_empties(
        self, auth_client, params
    ):
        page = get_page(auth_client, **params)

        assert NO_TX_YET in page.html
        assert NO_SPEND_YET in page.html
        assert NO_TX_IN_RANGE not in page.html
        assert NO_SPEND_IN_RANGE not in page.html

    @pytest.mark.parametrize("params", [
        {"from": "2026-03-01"},
        {"to": "2026-03-31"},
    ])
    def test_profile_one_sided_filter_with_no_matches_shows_range_empties(
        self, auth_client, params
    ):
        page = get_page(auth_client, **params)

        assert NO_TX_IN_RANGE in page.html
        assert NO_SPEND_IN_RANGE in page.html


# ------------------------------------------------------------------ #
# Validation errors                                                   #
# ------------------------------------------------------------------ #

class TestValidation:
    @pytest.mark.parametrize("value", [
        "abc",
        "2026-02-30",
        "2025-02-29",
        "2026-13-01",
        "2026-00-10",
        "0000-01-01",
        "2026-03",
        "01/03/2026",
        "2026-03-01T00:00:00",
        "2026-03-01' OR '1'='1",
        "'; DROP TABLE expenses; --",
        "9" * 2000,
    ])
    @pytest.mark.parametrize("field", ["from", "to"])
    def test_profile_invalid_date_shows_error_and_all_time(
        self, demo_client, field, value
    ):
        before = snapshot()

        page = get_page(demo_client, **{field: value})

        assert page.alerts == [INVALID_MSG]
        assert_demo_all_time(page)
        assert page.active_ranges == []
        assert snapshot() == before, "Bad input must not change the database"

    @pytest.mark.parametrize("params, inputs", [
        ({"from": "abc", "to": "2026-03-05"}, ("", "2026-03-05")),
        ({"from": "2026-03-20", "to": "abc"}, ("2026-03-20", "")),
        ({"from": "abc", "to": "def"}, ("", "")),
    ])
    def test_profile_one_bad_date_ignores_the_whole_range(
        self, demo_client, params, inputs
    ):
        page = get_page(demo_client, **params)

        assert page.alerts == [INVALID_MSG]
        assert ORDER_MSG not in page.html
        assert page.date_inputs == inputs, "Only the valid date is kept"
        assert_demo_all_time(page)
        assert page.active_ranges == []

    def test_profile_from_after_to_shows_error_and_keeps_dates(
        self, demo_client
    ):
        page = get_page(
            demo_client, **{"from": "2026-03-16", "to": "2026-03-05"}
        )

        assert page.alerts == [ORDER_MSG]
        assert INVALID_MSG not in page.html
        assert_demo_all_time(page)
        assert page.date_inputs == ("2026-03-16", "2026-03-05")
        assert page.active_ranges == []

    def test_profile_order_check_uses_parsed_dates(self, demo_client):
        # As plain text "2026-3-9" sorts after "2026-03-16"; as dates it
        # comes first, so this range is valid.
        page = get_page(
            demo_client, **{"from": "2026-3-9", "to": "2026-03-16"}
        )

        assert page.alerts == []
        assert page.descriptions == ["New shoes", "Movie tickets"]

    def test_profile_error_message_sits_in_filter_bar(self, demo_client):
        page = get_page(demo_client, **{"from": "abc"})

        email_at = page.html.index("alice@example.com")
        error_at = page.html.index(INVALID_MSG)
        stats_at = page.html.index("Total spent")
        assert email_at < error_at < stats_at


# ------------------------------------------------------------------ #
# Filter bar and quick ranges                                         #
# ------------------------------------------------------------------ #

class TestFilterBar:
    def test_filter_bar_sits_between_user_card_and_stats(self, demo_client):
        html = get_page(demo_client).html

        email_at = html.index("alice@example.com")
        stats_at = html.index("Total spent")
        for marker in (*QUICK_LABELS, 'name="from"', 'name="to"', "Apply"):
            assert email_at < html.find(marker, email_at) < stats_at, (
                f"'{marker}' should be between the user card and stats"
            )

    def test_filter_form_is_labelled_get_form_to_profile(self, demo_client):
        page = get_page(demo_client)

        forms = [
            form for form in page.forms
            if urlsplit(form.get("action", "")).path == "/profile"
        ]
        assert len(forms) == 1, "Expected one filter form"
        assert forms[0].get("method", "get").lower() == "get"
        for name, label in (("from", "From"), ("to", "To")):
            field = page.inputs[name]
            assert field["type"] == "date"
            assert page.labels.get(field.get("id")) == label
            assert field.get("tabindex") != "-1"
        apply_buttons = [b for b in page.buttons if b.get("text") == "Apply"]
        assert len(apply_buttons) == 1
        assert apply_buttons[0]["attrs"].get("type", "submit") == "submit"

    def test_filter_works_without_added_javascript_or_inline_styles(
        self, demo_client
    ):
        html = get_page(demo_client).html

        assert "<style" not in html
        assert not re.search(r"<[^>]*\sstyle\s*=", html)
        assert not re.search(r"<[^>]*\son[a-z]+\s*=", html)
        for attrs, body in re.findall(
            r"<script([^>]*)>(.*?)</script>", html, re.DOTALL
        ):
            assert "src=" in attrs and not body.strip(), "No inline scripts"

    @pytest.mark.parametrize("relative_path", [
        "templates/profile.html",
        "static/css/profile.css",
    ])
    def test_profile_files_contain_no_hex_colours(self, app, relative_path):
        source = (Path(app.root_path) / relative_path).read_text(
            encoding="utf-8"
        )
        if relative_path.endswith(".css"):
            source = re.sub(r"/\*.*?\*/", "", source, flags=re.DOTALL)
            pattern = r":[^;{}]*#[0-9a-fA-F]{3,8}\b"
        else:
            pattern = (
                r"(?<!&)#(?:[0-9a-fA-F]{8}|[0-9a-fA-F]{6}|[0-9a-fA-F]{3,4})\b"
            )

        assert re.findall(pattern, source) == []


class TestQuickRanges:
    @pytest.mark.parametrize("today, this_month, last_month, this_year", [
        pytest.param(
            date(2026, 1, 15),
            ("2026-01-01", "2026-01-31"),
            ("2025-12-01", "2025-12-31"),
            ("2026-01-01", "2026-12-31"),
            id="january",
        ),
        pytest.param(
            date(2026, 3, 31),
            ("2026-03-01", "2026-03-31"),
            ("2026-02-01", "2026-02-28"),
            ("2026-01-01", "2026-12-31"),
            id="march-after-28-day-february",
        ),
        pytest.param(
            date(2028, 3, 1),
            ("2028-03-01", "2028-03-31"),
            ("2028-02-01", "2028-02-29"),
            ("2028-01-01", "2028-12-31"),
            id="march-after-leap-february",
        ),
        pytest.param(
            date(2026, 2, 1),
            ("2026-02-01", "2026-02-28"),
            ("2026-01-01", "2026-01-31"),
            ("2026-01-01", "2026-12-31"),
            id="february",
        ),
        pytest.param(
            date(2026, 12, 31),
            ("2026-12-01", "2026-12-31"),
            ("2026-11-01", "2026-11-30"),
            ("2026-01-01", "2026-12-31"),
            id="december",
        ),
    ])
    def test_quick_range_links_have_expected_dates(
        self, auth_client, monkeypatch, today, this_month, last_month,
        this_year
    ):
        set_today(monkeypatch, today)

        page = get_page(auth_client)

        for label, (start, end) in (
            ("This month", this_month),
            ("Last month", last_month),
            ("This year", this_year),
        ):
            assert page.quick_query(label) == {"from": start, "to": end}, label
        assert page.quick_query("All time") == {}

    @pytest.mark.parametrize("today, label, dates, shown", [
        pytest.param(
            date(2026, 3, 15), "This month", ("2026-03-01", "2026-03-31"),
            ["2026-03-31", "2026-03-01"], id="this-month",
        ),
        pytest.param(
            date(2026, 3, 15), "Last month", ("2026-02-01", "2026-02-28"),
            ["2026-02-28", "2026-02-01"], id="last-month",
        ),
        pytest.param(
            date(2026, 1, 10), "Last month", ("2025-12-01", "2025-12-31"),
            ["2025-12-31", "2025-12-01"], id="last-month-in-january",
        ),
        pytest.param(
            date(2026, 3, 15), "This year", ("2026-01-01", "2026-12-31"),
            ["2026-12-31", "2026-03-31", "2026-03-01", "2026-02-28",
             "2026-02-01", "2026-01-01"],
            id="this-year",
        ),
        pytest.param(
            date(2026, 3, 15), "All time", ("", ""),
            ["2027-01-01", "2026-12-31", "2026-03-31", "2026-03-01",
             "2026-02-28", "2026-02-01", "2026-01-01", "2025-12-31",
             "2025-12-01", "2025-11-30"],
            id="all-time",
        ),
    ])
    def test_following_quick_range_filters_fills_inputs_and_marks_active(
        self, auth_client, user_id, monkeypatch, today, label, dates, shown
    ):
        set_today(monkeypatch, today)
        for day in (
            "2025-11-30", "2025-12-01", "2025-12-31", "2026-01-01",
            "2026-02-01", "2026-02-28", "2026-03-01", "2026-03-31",
            "2026-12-31", "2027-01-01",
        ):
            add_expense(user_id, day)
        href = get_page(auth_client).quick_link(label)["href"]

        page = get_page(auth_client, href)

        assert page.descriptions == shown
        assert page.count == str(len(shown))
        assert page.total == f"₹{10 * len(shown):,.2f}"
        assert page.date_inputs == dates
        assert page.active_ranges == [label]
        assert page.alerts == []

    def test_manually_entered_matching_dates_mark_quick_range_active(
        self, auth_client, monkeypatch
    ):
        set_today(monkeypatch, date(2026, 3, 15))

        page = get_page(
            auth_client, **{"from": "2026-03-01", "to": "2026-03-31"}
        )

        assert page.active_ranges == ["This month"]

    @pytest.mark.parametrize("params", [
        {"from": "2026-03-01"},
        {"to": "2026-03-31"},
        {"from": "2026-03-01", "to": "2026-03-30"},
    ])
    def test_partial_match_marks_no_quick_range_active(
        self, auth_client, monkeypatch, params
    ):
        set_today(monkeypatch, date(2026, 3, 15))

        page = get_page(auth_client, **params)

        assert page.active_ranges == []


# ------------------------------------------------------------------ #
# Isolation and side effects                                          #
# ------------------------------------------------------------------ #

class TestIsolationAndSideEffects:
    def test_profile_filtered_view_shows_only_own_expenses(
        self, demo_client
    ):
        other_id = db.create_user("Bob Other", "bob@example.com", PASSWORD)
        add_expense(other_id, "2026-03-10", 5000.0, "Shopping", "Bob secret")

        page = get_page(
            demo_client,
            **{"from": "2026-03-05", "to": "2026-03-16",
               "user_id": str(other_id)},
        )

        assert "Bob secret" not in page.html
        assert page.total == "₹255.89"
        assert page.count == "4"
        assert page.top == "Bills"

    def test_profile_viewing_and_filtering_changes_no_rows(
        self, demo_client, monkeypatch
    ):
        set_today(monkeypatch, date(2026, 3, 15))
        before = snapshot()

        page = get_page(demo_client)
        for label in QUICK_LABELS:
            get_page(demo_client, page.quick_link(label)["href"])
        get_page(demo_client, **{"from": "2026-03-05", "to": "2026-03-16"})
        get_page(demo_client, **{"from": "2026-03-16", "to": "2026-03-05"})
        get_page(demo_client, **{"from": "abc"})

        assert snapshot() == before

    def test_profile_range_is_not_stored_in_session(self, demo_client):
        with demo_client.session_transaction() as session:
            before = dict(session)

        get_page(demo_client, **{"from": "2026-03-05", "to": "2026-03-16"})

        with demo_client.session_transaction() as session:
            assert dict(session) == before
        assert_demo_all_time(get_page(demo_client))

    def test_profile_filtered_url_gives_same_result_on_refresh(
        self, demo_client
    ):
        url = "/profile?from=2026-03-05&to=2026-03-16"

        first = get_page(demo_client, url)
        second = get_page(demo_client, url)

        for page in (first, second):
            assert page.total == "₹255.89"
            assert page.date_inputs == ("2026-03-05", "2026-03-16")


# ------------------------------------------------------------------ #
# Database helpers                                                    #
# ------------------------------------------------------------------ #

class TestDateHelpers:
    @pytest.fixture
    def seeded_id(self, user_id):
        add_demo_expenses(user_id)
        other_id = db.create_user("Bob Other", "bob@example.com", PASSWORD)
        add_expense(other_id, "2026-03-10", 5000.0, "Shopping", "Bob secret")
        return user_id

    @pytest.mark.parametrize("bounds, count, total, top", [
        ({}, 8, 386.44, "Bills"),
        ({"date_from": None, "date_to": None}, 8, 386.44, "Bills"),
        ({"date_from": "2026-03-16"}, 3, 162.95, "Shopping"),
        ({"date_to": "2026-03-05"}, 3, 177.50, "Bills"),
        ({"date_from": "2026-03-05", "date_to": "2026-03-16"},
         4, 255.89, "Bills"),
        ({"date_from": "2020-01-01", "date_to": "2020-01-31"}, 0, 0, None),
    ])
    def test_helpers_apply_inclusive_optional_bounds(
        self, seeded_id, bounds, count, total, top
    ):
        stats = db.get_expense_stats(seeded_id, **bounds)
        recent = db.get_recent_expenses(seeded_id, **bounds)
        categories = db.get_category_totals(seeded_id, **bounds)

        assert stats["transaction_count"] == count
        assert stats["total_spent"] == pytest.approx(total)
        assert stats["top_category"] == top
        assert len(recent) == count
        assert sum(row["total"] for row in categories) == pytest.approx(total)
        assert (categories[0]["name"] if categories else None) == top

    def test_get_recent_expenses_applies_limit_within_range(self, seeded_id):
        rows = db.get_recent_expenses(
            seeded_id, limit=2,
            date_from="2026-03-05", date_to="2026-03-16",
        )

        assert [row["description"] for row in rows] == [
            "New shoes", "Movie tickets",
        ]
