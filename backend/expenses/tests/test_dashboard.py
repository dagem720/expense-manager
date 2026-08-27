from datetime import date, timedelta
from decimal import Decimal

import pytest

from expenses.models import Category, Expense

pytestmark = pytest.mark.django_db


def _by_currency_map(data, key="by_currency"):
    return {row["currency"]: row for row in data[key]}


def test_dashboard_aggregates_match_hand_computed_totals(auth_client, food_category, monkeypatch):
    client, user = auth_client()
    travel = Category.objects.get(name="Travel")
    bills = Category.objects.get(name="Bills")

    today = date(2026, 8, 27)
    week_start = today - timedelta(days=today.weekday())

    class FrozenTimezone:
        @staticmethod
        def now():
            from datetime import datetime, timezone as dt_timezone

            return datetime(today.year, today.month, today.day, tzinfo=dt_timezone.utc)

    import expenses.views as views_module

    monkeypatch.setattr(views_module, "timezone", FrozenTimezone)

    Expense.objects.create(user=user, category=food_category, amount="10.00", date=date(2026, 8, 1))
    Expense.objects.create(user=user, category=food_category, amount="15.00", date=date(2026, 8, 20))
    Expense.objects.create(user=user, category=travel, amount="100.00", date=date(2026, 7, 5))
    # three same-week expenses in one category: highest *count* but not
    # highest *total* — this is what distinguishes frequent_category from
    # top_category, and week_start is always within the last 6 days of
    # `today` regardless of what weekday `today` actually is.
    for _ in range(3):
        Expense.objects.create(user=user, category=bills, amount="5.00", date=week_start)

    # another user's data must never leak into these totals
    from django.contrib.auth import get_user_model

    other = get_user_model().objects.create_user(email="other-dash@example.com", password="a-strong-pass-1")
    Expense.objects.create(user=other, category=food_category, amount="9999.00", date=date(2026, 8, 1))

    response = client.get("/api/dashboard")
    data = response.json()["data"]

    assert response.status_code == 200
    assert Decimal(_by_currency_map(data)["USD"]["total"]) == Decimal("140.00")
    assert data["expense_count"] == 6
    # everything above except the Travel row
    assert Decimal(_by_currency_map(data, "monthly_by_currency")["USD"]["total"]) == Decimal("40.00")
    # only the three Bills rows
    assert Decimal(_by_currency_map(data, "weekly_by_currency")["USD"]["total"]) == Decimal("15.00")

    by_category = {row["category_name"]: row for row in data["by_category"]}
    assert Decimal(by_category["Food"]["total"]) == Decimal("25.00")
    assert Decimal(by_category["Travel"]["total"]) == Decimal("100.00")
    assert Decimal(by_category["Bills"]["total"]) == Decimal("15.00")
    assert by_category["Bills"]["count"] == 3

    top_category_by_currency = _by_currency_map(data, "top_category_by_currency")
    assert top_category_by_currency["USD"]["category_name"] == "Travel"  # highest total

    assert data["frequent_category"]["category_name"] == "Bills"  # highest count, across all currencies

    biggest_by_currency = _by_currency_map(data, "biggest_expense_by_currency")
    assert biggest_by_currency["USD"]["category_name"] == "Travel"
    assert Decimal(biggest_by_currency["USD"]["amount"]) == Decimal("100.00")

    assert data["base_currency"] == "USD"


def test_dashboard_shows_every_currency_separately_not_blended(auth_client, food_category):
    client, user = auth_client()

    Expense.objects.create(user=user, category=food_category, amount="10.00", currency="USD", date=date(2026, 8, 1))
    Expense.objects.create(user=user, category=food_category, amount="9000.00", currency="EUR", date=date(2026, 8, 2))

    response = client.get("/api/dashboard")
    data = response.json()["data"]

    # both currencies show up, each with its own honest total — never
    # summed into one number
    by_currency = _by_currency_map(data)
    assert Decimal(by_currency["USD"]["total"]) == Decimal("10.00")
    assert Decimal(by_currency["EUR"]["total"]) == Decimal("9000.00")
    assert data["expense_count"] == 2

    # top category and biggest expense are also broken out per currency —
    # nothing about the EUR expense is left out of the dashboard
    top_by_currency = _by_currency_map(data, "top_category_by_currency")
    assert set(top_by_currency.keys()) == {"USD", "EUR"}
    assert Decimal(top_by_currency["EUR"]["total"]) == Decimal("9000.00")

    biggest_by_currency = _by_currency_map(data, "biggest_expense_by_currency")
    assert set(biggest_by_currency.keys()) == {"USD", "EUR"}
    assert Decimal(biggest_by_currency["EUR"]["amount"]) == Decimal("9000.00")


def test_dashboard_frequent_category_spans_all_currencies(auth_client, food_category):
    client, user = auth_client()
    travel = Category.objects.get(name="Travel")

    # Food: 2 transactions split across currencies; Travel: 1 big transaction.
    # Frequent category must be Food by *count*, even though no single
    # currency alone shows 2 Food transactions.
    Expense.objects.create(user=user, category=food_category, amount="10.00", currency="USD", date=date(2026, 8, 1))
    Expense.objects.create(user=user, category=food_category, amount="8.00", currency="EUR", date=date(2026, 8, 2))
    Expense.objects.create(user=user, category=travel, amount="500.00", currency="USD", date=date(2026, 8, 3))

    response = client.get("/api/dashboard")
    data = response.json()["data"]

    assert data["frequent_category"]["category_name"] == "Food"
    assert data["frequent_category"]["count"] == 2


def test_dashboard_with_no_expenses_returns_nulls_not_errors(auth_client):
    client, _user = auth_client()

    response = client.get("/api/dashboard")
    data = response.json()["data"]

    assert response.status_code == 200
    assert data["expense_count"] == 0
    assert data["by_category"] == []
    assert data["by_currency"] == []
    assert data["monthly_by_currency"] == []
    assert data["weekly_by_currency"] == []
    assert data["top_category_by_currency"] == []
    assert data["frequent_category"] is None
    assert data["biggest_expense_by_currency"] == []
    # zero-filled: even with no expenses, the default 6-month window still
    # yields one $0 bucket per month rather than an empty chart
    assert len(data["trend"]["points"]) == 6
    assert all(Decimal(p["total"]) == Decimal("0") for p in data["trend"]["points"])


def test_dashboard_by_currency_breakdown(auth_client, food_category):
    client, user = auth_client()

    Expense.objects.create(user=user, category=food_category, amount="10.00", currency="USD", date=date(2026, 8, 1))
    Expense.objects.create(user=user, category=food_category, amount="20.00", currency="USD", date=date(2026, 8, 2))
    Expense.objects.create(user=user, category=food_category, amount="5.00", currency="EUR", date=date(2026, 8, 3))

    response = client.get("/api/dashboard")
    by_currency = _by_currency_map(response.json()["data"])

    assert Decimal(by_currency["USD"]["total"]) == Decimal("30.00")
    assert by_currency["USD"]["count"] == 2
    assert Decimal(by_currency["EUR"]["total"]) == Decimal("5.00")
    assert by_currency["EUR"]["count"] == 1


def test_dashboard_category_filter_narrows_everything(auth_client, food_category):
    client, user = auth_client()
    travel = Category.objects.get(name="Travel")

    Expense.objects.create(user=user, category=food_category, amount="10.00", date=date(2026, 8, 1))
    Expense.objects.create(user=user, category=travel, amount="200.00", date=date(2026, 8, 2))

    response = client.get("/api/dashboard", {"category": food_category.id})
    data = response.json()["data"]

    assert data["expense_count"] == 1
    assert Decimal(_by_currency_map(data)["USD"]["total"]) == Decimal("10.00")
    assert [row["category_name"] for row in data["by_category"]] == ["Food"]


def test_dashboard_currency_filter_becomes_the_reporting_currency(auth_client, food_category):
    client, user = auth_client()

    Expense.objects.create(user=user, category=food_category, amount="10.00", currency="USD", date=date(2026, 8, 1))
    Expense.objects.create(user=user, category=food_category, amount="9000.00", currency="EUR", date=date(2026, 8, 2))

    response = client.get("/api/dashboard", {"currency": "EUR"})
    data = response.json()["data"]

    assert data["base_currency"] == "EUR"
    assert data["expense_count"] == 1  # currency is a real filter, not just a reporting choice
    by_currency = _by_currency_map(data)
    assert list(by_currency.keys()) == ["EUR"]
    assert Decimal(by_currency["EUR"]["total"]) == Decimal("9000.00")


def test_dashboard_rejects_unknown_currency_filter(auth_client):
    client, _user = auth_client()
    response = client.get("/api/dashboard", {"currency": "XXX"})
    assert response.status_code == 400


def test_dashboard_date_range_filter(auth_client, food_category):
    client, user = auth_client()

    Expense.objects.create(user=user, category=food_category, amount="10.00", date=date(2026, 8, 5))
    Expense.objects.create(user=user, category=food_category, amount="20.00", date=date(2026, 8, 15))
    Expense.objects.create(user=user, category=food_category, amount="30.00", date=date(2026, 9, 1))

    response = client.get("/api/dashboard", {"date_from": "2026-08-01", "date_to": "2026-08-31"})
    data = response.json()["data"]

    assert data["expense_count"] == 2
    assert Decimal(_by_currency_map(data)["USD"]["total"]) == Decimal("30.00")


def test_dashboard_trend_granularity_daily_and_weekly(auth_client, food_category, monkeypatch):
    client, user = auth_client()

    today = date(2026, 8, 27)

    class FrozenTimezone:
        @staticmethod
        def now():
            from datetime import datetime, timezone as dt_timezone

            return datetime(today.year, today.month, today.day, tzinfo=dt_timezone.utc)

    import expenses.views as views_module

    monkeypatch.setattr(views_module, "timezone", FrozenTimezone)

    Expense.objects.create(user=user, category=food_category, amount="10.00", date=date(2026, 8, 27))
    Expense.objects.create(user=user, category=food_category, amount="5.00", date=date(2026, 8, 27))
    Expense.objects.create(user=user, category=food_category, amount="20.00", date=date(2026, 8, 20))

    daily = client.get("/api/dashboard", {"granularity": "daily"}).json()["data"]["trend"]
    assert daily["granularity"] == "daily"
    # sparse: only the 2 days that actually have an expense appear — no
    # padding for the 28 days in the window with nothing on them
    assert len(daily["points"]) == 2
    points_by_day = {p["period"]: p for p in daily["points"]}
    assert Decimal(points_by_day["2026-08-27"]["total"]) == Decimal("15.00")
    assert points_by_day["2026-08-27"]["period_end"] == "2026-08-27"
    assert Decimal(points_by_day["2026-08-20"]["total"]) == Decimal("20.00")

    # weekly = last 3 months, each split into 4 fixed buckets (days 1-7,
    # 8-14, 15-21, 22-end) — zero-filled, so an empty bucket still appears
    weekly = client.get("/api/dashboard", {"granularity": "weekly"}).json()["data"]["trend"]
    assert weekly["granularity"] == "weekly"
    assert len(weekly["points"]) == 12  # 3 months (Jun/Jul/Aug) x 4 buckets
    points_by_week = {p["period"]: p for p in weekly["points"]}
    # Aug 20 falls in the 15-21 bucket; Aug 27 falls in the 22-end bucket —
    # each keeps its own total, and the 8-14 bucket in between is $0.
    assert Decimal(points_by_week["2026-08-15"]["total"]) == Decimal("20.00")
    assert Decimal(points_by_week["2026-08-22"]["total"]) == Decimal("15.00")
    assert Decimal(points_by_week["2026-08-08"]["total"]) == Decimal("0")
    assert points_by_week["2026-08-15"]["period_end"] == "2026-08-21"
    # the 22-end bucket runs to the actual end of the month, not a fixed 6 days
    assert points_by_week["2026-08-22"]["period_end"] == "2026-08-31"


def test_dashboard_weekly_buckets_never_span_two_months(auth_client, food_category, monkeypatch):
    client, user = auth_client()

    today = date(2026, 8, 27)

    class FrozenTimezone:
        @staticmethod
        def now():
            from datetime import datetime, timezone as dt_timezone

            return datetime(today.year, today.month, today.day, tzinfo=dt_timezone.utc)

    import expenses.views as views_module

    monkeypatch.setattr(views_module, "timezone", FrozenTimezone)
    Expense.objects.create(user=user, category=food_category, amount="1.00", date=date(2026, 8, 1))

    points = client.get("/api/dashboard", {"granularity": "weekly"}).json()["data"]["trend"]["points"]

    assert len(points) == 12
    for point in points:
        start = date.fromisoformat(point["period"])
        end = date.fromisoformat(point["period_end"])
        assert (start.year, start.month) == (end.year, end.month), point
    # exactly 4 buckets per month, one starting on each of the fixed days
    months = {(date.fromisoformat(p["period"]).year, date.fromisoformat(p["period"]).month) for p in points}
    assert len(months) == 3
    for year, month in months:
        starts = sorted(date.fromisoformat(p["period"]).day for p in points if date.fromisoformat(p["period"]).month == month)
        assert starts == [1, 8, 15, 22]


def test_dashboard_trend_window_follows_explicit_date_filter(auth_client, food_category):
    client, user = auth_client()

    Expense.objects.create(user=user, category=food_category, amount="10.00", date=date(2026, 8, 5))
    Expense.objects.create(user=user, category=food_category, amount="999.00", date=date(2026, 1, 1))

    response = client.get(
        "/api/dashboard", {"date_from": "2026-08-01", "date_to": "2026-08-31", "granularity": "monthly"}
    )
    points = response.json()["data"]["trend"]["points"]

    # the January expense must not sneak into a trend window explicitly
    # constrained to August
    assert len(points) == 1
    assert Decimal(points[0]["total"]) == Decimal("10.00")
