import pytest

from expenses.models import Expense

pytestmark = pytest.mark.django_db


def test_create_expense_requires_amount_date_category(auth_client):
    client, _user = auth_client()
    response = client.post("/api/expenses", {"description": "no amount"}, format="json")

    assert response.status_code == 400
    details = response.data["error"]["details"]
    assert "amount" in details
    assert "date" in details
    assert "category" in details


def test_create_expense_rejects_non_positive_amount(auth_client, food_category):
    client, _user = auth_client()
    response = client.post(
        "/api/expenses",
        {"amount": "0", "date": "2026-08-01", "category": food_category.id},
        format="json",
    )
    assert response.status_code == 400
    assert "amount" in response.data["error"]["details"]


def test_create_expense_rejects_future_date(auth_client, food_category):
    client, _user = auth_client()
    response = client.post(
        "/api/expenses",
        {"amount": "10.00", "date": "2099-01-01", "category": food_category.id},
        format="json",
    )
    assert response.status_code == 400
    assert "date" in response.data["error"]["details"]


def test_create_update_delete_expense_happy_path(auth_client, food_category):
    client, user = auth_client()

    create_response = client.post(
        "/api/expenses",
        {"amount": "42.50", "date": "2026-08-15", "description": "lunch", "category": food_category.id},
        format="json",
    )
    assert create_response.status_code == 201
    expense_id = create_response.data["data"]["id"]
    assert Expense.objects.get(id=expense_id).user_id == user.id

    update_response = client.patch(f"/api/expenses/{expense_id}", {"amount": "50.00"}, format="json")
    assert update_response.status_code == 200
    assert update_response.data["data"]["amount"] == "50.00"

    delete_response = client.delete(f"/api/expenses/{expense_id}")
    assert delete_response.status_code == 204
    assert not Expense.objects.filter(id=expense_id).exists()


def test_search_filter_and_sort(auth_client, food_category):
    from expenses.models import Category

    client, user = auth_client()
    travel = Category.objects.get(name="Travel")

    Expense.objects.create(user=user, category=food_category, amount="10.00", date="2026-08-01", description="groceries")
    Expense.objects.create(user=user, category=travel, amount="200.00", date="2026-08-10", description="flight")
    Expense.objects.create(user=user, category=food_category, amount="5.00", date="2026-08-05", description="coffee")

    search = client.get("/api/expenses", {"search": "flight"})
    assert [row["description"] for row in search.data["data"]["results"]] == ["flight"]

    by_category = client.get("/api/expenses", {"category": food_category.id})
    assert len(by_category.data["data"]["results"]) == 2

    date_range = client.get("/api/expenses", {"date_from": "2026-08-05", "date_to": "2026-08-10"})
    amounts = {row["amount"] for row in date_range.data["data"]["results"]}
    assert amounts == {"5.00", "200.00"}

    sorted_by_amount = client.get("/api/expenses", {"ordering": "amount"})
    amounts_in_order = [row["amount"] for row in sorted_by_amount.data["data"]["results"]]
    assert amounts_in_order == sorted(amounts_in_order, key=float)
