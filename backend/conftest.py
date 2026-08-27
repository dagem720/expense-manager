import pytest
from django.contrib.auth import get_user_model
from django.core.cache import cache
from rest_framework.test import APIClient

from expenses.models import Category

User = get_user_model()


@pytest.fixture(autouse=True)
def clear_throttle_cache():
    # DRF's rate throttles share the default cache; without clearing it,
    # tests that log in repeatedly from the same "IP" trip the login
    # throttle set up to blunt real credential stuffing.
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def make_user(db):
    def _make(email="user@example.com", password="a-strong-pass-1"):
        return User.objects.create_user(email=email, password=password)

    return _make


@pytest.fixture
def auth_client(make_user):
    def _client(email="user@example.com", password="a-strong-pass-1"):
        user = make_user(email=email, password=password)
        client = APIClient()
        response = client.post("/api/auth/login", {"email": email, "password": password}, format="json")
        assert response.status_code == 200
        return client, user

    return _client


@pytest.fixture
def food_category(db):
    return Category.objects.get(name="Food", is_default=True)
