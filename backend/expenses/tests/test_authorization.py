import pytest

from expenses.models import Expense

pytestmark = pytest.mark.django_db


def test_user_cannot_list_another_users_expenses(auth_client, food_category):
    client_a, user_a = auth_client("a@example.com")
    client_b, user_b = auth_client("b@example.com")

    Expense.objects.create(user=user_a, category=food_category, amount="10.00", date="2026-08-01")
    Expense.objects.create(user=user_b, category=food_category, amount="20.00", date="2026-08-02")

    response = client_a.get("/api/expenses")
    ids = [row["id"] for row in response.data["data"]["results"]]
    assert len(ids) == 1
    assert Expense.objects.get(user=user_a).id in ids


def test_user_cannot_retrieve_another_users_expense_returns_404(auth_client, food_category):
    client_a, user_a = auth_client("a2@example.com")
    client_b, user_b = auth_client("b2@example.com")

    other_expense = Expense.objects.create(user=user_b, category=food_category, amount="15.00", date="2026-08-01")

    response = client_a.get(f"/api/expenses/{other_expense.id}")
    assert response.status_code == 404


def test_user_cannot_update_another_users_expense(auth_client, food_category):
    client_a, user_a = auth_client("a3@example.com")
    client_b, user_b = auth_client("b3@example.com")

    other_expense = Expense.objects.create(user=user_b, category=food_category, amount="15.00", date="2026-08-01")

    response = client_a.patch(f"/api/expenses/{other_expense.id}", {"amount": "999.00"}, format="json")
    assert response.status_code == 404
    other_expense.refresh_from_db()
    assert str(other_expense.amount) == "15.00"


def test_user_cannot_delete_another_users_expense(auth_client, food_category):
    client_a, user_a = auth_client("a4@example.com")
    client_b, user_b = auth_client("b4@example.com")

    other_expense = Expense.objects.create(user=user_b, category=food_category, amount="15.00", date="2026-08-01")

    response = client_a.delete(f"/api/expenses/{other_expense.id}")
    assert response.status_code == 404
    assert Expense.objects.filter(id=other_expense.id).exists()


def test_unauthenticated_request_is_rejected():
    from rest_framework.test import APIClient

    response = APIClient().get("/api/expenses")
    assert response.status_code == 401
