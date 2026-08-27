from datetime import date, timedelta
from decimal import Decimal

import pytest

from expenses.models import Category, Expense

pytestmark = pytest.mark.django_db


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
    assert Decimal(data["total_expenses"]) == Decimal("140.00")
    assert data["expense_count"] == 6
    assert Decimal(data["monthly_expenses"]) == Decimal("40.00")  # everything above except the Travel row
    assert Decimal(data["weekly_expenses"]) == Decimal("15.00")  # only the three Bills rows

    by_category = {row["category_name"]: row for row in data["by_category"]}
    assert Decimal(by_category["Food"]["total"]) == Decimal("25.00")
    assert Decimal(by_category["Travel"]["total"]) == Decimal("100.00")
    assert Decimal(by_category["Bills"]["total"]) == Decimal("15.00")
    assert by_category["Bills"]["count"] == 3

    assert data["top_category"]["category_name"] == "Travel"  # highest total
    assert data["frequent_category"]["category_name"] == "Bills"  # highest count

    assert data["biggest_expense"]["category_name"] == "Travel"
    assert Decimal(data["biggest_expense"]["amount"]) == Decimal("100.00")

    assert data["base_currency"] == "USD"
    assert data["other_currency_count"] == 0


def test_dashboard_excludes_other_currencies_from_monetary_totals(auth_client, food_category):
    client, user = auth_client()

    Expense.objects.create(user=user, category=food_category, amount="10.00", currency="USD", date=date(2026, 8, 1))
    Expense.objects.create(user=user, category=food_category, amount="9000.00", currency="EUR", date=date(2026, 8, 2))

    response = client.get("/api/dashboard")
    data = response.json()["data"]

    # the huge EUR expense must not bleed into a USD total
    assert Decimal(data["total_expenses"]) == Decimal("10.00")
    assert data["other_currency_count"] == 1
    # count itself is currency-agnostic — both expenses are counted
    assert data["expense_count"] == 2


def test_dashboard_with_no_expenses_returns_nulls_not_errors(auth_client):
    client, _user = auth_client()

    response = client.get("/api/dashboard")
    data = response.json()["data"]

    assert response.status_code == 200
    assert data["expense_count"] == 0
    assert data["by_category"] == []
    assert data["top_category"] is None
    assert data["frequent_category"] is None
    assert data["biggest_expense"] is None
