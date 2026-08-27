import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

User = get_user_model()

pytestmark = pytest.mark.django_db


def test_cookie_authenticated_write_without_csrf_token_is_rejected(food_category):
    """
    With real CSRF enforcement on (as it is for real browser traffic), a
    state-changing request that carries the auth cookie but not a matching
    CSRF token must be rejected — this is what stops a malicious site from
    silently using a logged-in victim's cookie to create/delete expenses.
    """
    User.objects.create_user(email="csrf@example.com", password="a-strong-pass-1")
    client = APIClient(enforce_csrf_checks=True)
    client.post("/api/auth/login", {"email": "csrf@example.com", "password": "a-strong-pass-1"}, format="json")

    response = client.post(
        "/api/expenses",
        {"amount": "10.00", "date": "2026-08-01", "category": food_category.id},
        format="json",
    )
    assert response.status_code == 403


def test_cookie_authenticated_write_with_csrf_token_succeeds(food_category):
    User.objects.create_user(email="csrf2@example.com", password="a-strong-pass-1")
    client = APIClient(enforce_csrf_checks=True)
    client.post("/api/auth/login", {"email": "csrf2@example.com", "password": "a-strong-pass-1"}, format="json")

    csrf_token = client.cookies["csrftoken"].value
    response = client.post(
        "/api/expenses",
        {"amount": "10.00", "date": "2026-08-01", "category": food_category.id},
        format="json",
        HTTP_X_CSRFTOKEN=csrf_token,
    )
    assert response.status_code == 201


def test_bearer_header_auth_is_not_subject_to_csrf(food_category):
    """A non-browser client using the Authorization header (no ambient
    cookie) shouldn't need a CSRF token at all."""
    from rest_framework_simplejwt.tokens import RefreshToken

    user = User.objects.create_user(email="csrf3@example.com", password="a-strong-pass-1")
    token = str(RefreshToken.for_user(user).access_token)

    client = APIClient(enforce_csrf_checks=True)
    response = client.post(
        "/api/expenses",
        {"amount": "10.00", "date": "2026-08-01", "category": food_category.id},
        format="json",
        HTTP_AUTHORIZATION=f"Bearer {token}",
    )
    assert response.status_code == 201
