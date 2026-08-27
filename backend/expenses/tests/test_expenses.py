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
    assert create_response.data["data"]["currency"] == "USD"  # default when not specified

    update_response = client.patch(f"/api/expenses/{expense_id}", {"amount": "50.00"}, format="json")
    assert update_response.status_code == 200
    assert update_response.data["data"]["amount"] == "50.00"

    delete_response = client.delete(f"/api/expenses/{expense_id}")
    assert delete_response.status_code == 204
    assert not Expense.objects.filter(id=expense_id).exists()


def test_create_expense_with_explicit_currency(auth_client, food_category):
    client, _user = auth_client()
    response = client.post(
        "/api/expenses",
        {"amount": "10.00", "date": "2026-08-01", "category": food_category.id, "currency": "EUR"},
        format="json",
    )
    assert response.status_code == 201
    assert response.data["data"]["currency"] == "EUR"


def test_create_expense_rejects_unknown_currency(auth_client, food_category):
    client, _user = auth_client()
    response = client.post(
        "/api/expenses",
        {"amount": "10.00", "date": "2026-08-01", "category": food_category.id, "currency": "XXX"},
        format="json",
    )
    assert response.status_code == 400
    assert "currency" in response.data["error"]["details"]


def test_bulk_delete_removes_only_own_expenses(auth_client, food_category):
    client_a, user_a = auth_client("bulk-a@example.com")
    client_b, user_b = auth_client("bulk-b@example.com")

    a1 = Expense.objects.create(user=user_a, category=food_category, amount="10.00", date="2026-08-01")
    a2 = Expense.objects.create(user=user_a, category=food_category, amount="20.00", date="2026-08-02")
    b1 = Expense.objects.create(user=user_b, category=food_category, amount="30.00", date="2026-08-03")

    response = client_a.post("/api/expenses/bulk-delete", {"ids": [a1.id, a2.id, b1.id]}, format="json")

    assert response.status_code == 200
    assert response.data["data"]["deleted_count"] == 2  # b1 silently ignored, not user_a's
    assert not Expense.objects.filter(id__in=[a1.id, a2.id]).exists()
    assert Expense.objects.filter(id=b1.id).exists()


def test_bulk_delete_requires_non_empty_ids(auth_client):
    client, _user = auth_client()
    response = client.post("/api/expenses/bulk-delete", {"ids": []}, format="json")
    assert response.status_code == 400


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


def test_sort_by_column_header_fields(auth_client, food_category):
    from expenses.models import Category

    client, user = auth_client()
    travel = Category.objects.get(name="Travel")

    Expense.objects.create(user=user, category=travel, amount="10.00", date="2026-08-01", description="zebra")
    Expense.objects.create(user=user, category=food_category, amount="20.00", date="2026-08-02", description="apple")

    # "category" orders by the category's name, not its internal id
    by_category_name = client.get("/api/expenses", {"ordering": "category"})
    names_in_order = [row["category_name"] for row in by_category_name.data["data"]["results"]]
    assert names_in_order == sorted(names_in_order)

    by_category_name_desc = client.get("/api/expenses", {"ordering": "-category"})
    names_desc = [row["category_name"] for row in by_category_name_desc.data["data"]["results"]]
    assert names_desc == sorted(names_desc, reverse=True)

    by_description = client.get("/api/expenses", {"ordering": "description"})
    descriptions_in_order = [row["description"] for row in by_description.data["data"]["results"]]
    assert descriptions_in_order == sorted(descriptions_in_order)


def test_sort_rejects_arbitrary_field(auth_client):
    client, _user = auth_client()
    # an unrecognized ordering field is ignored (falls back to the default
    # ordering) rather than erroring or executing an arbitrary column sort
    response = client.get("/api/expenses", {"ordering": "user__password"})
    assert response.status_code == 200
