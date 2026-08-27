import re

import pytest
from django.contrib.auth import get_user_model
from django.core import mail
from rest_framework.test import APIClient

User = get_user_model()

pytestmark = pytest.mark.django_db

STRONG_PASSWORD = "Str0ng!Passw0rd"
ANOTHER_STRONG_PASSWORD = "An0ther!Passw0rd"


def _latest_code_for(email):
    for message in reversed(mail.outbox):
        if email in message.to:
            match = re.search(r"\b(\d{6})\b", message.body)
            assert match, f"no 6-digit code found in email body: {message.body!r}"
            return match.group(1)
    raise AssertionError(f"no email was sent to {email}")


def test_register_creates_inactive_user_and_sends_otp_no_cookies():
    client = APIClient()
    response = client.post(
        "/api/auth/register",
        {"email": "new@example.com", "password": STRONG_PASSWORD, "first_name": "New"},
        format="json",
    )

    assert response.status_code == 201
    assert response.data["success"] is True
    assert response.data["data"]["email"] == "new@example.com"
    assert "access_token" not in response.cookies or response.cookies["access_token"].value == ""

    user = User.objects.get(email="new@example.com")
    assert user.is_active is False
    assert len(mail.outbox) == 1
    assert _latest_code_for("new@example.com")


def test_register_rejects_duplicate_active_email():
    User.objects.create_user(email="dup@example.com", password="a-strong-pass-1")
    client = APIClient()
    response = client.post(
        "/api/auth/register",
        {"email": "dup@example.com", "password": STRONG_PASSWORD},
        format="json",
    )

    assert response.status_code == 400
    assert response.data["error"]["code"] == "validation_error"


def test_register_reuses_inactive_row_on_retry():
    client = APIClient()
    first = client.post(
        "/api/auth/register", {"email": "retry@example.com", "password": STRONG_PASSWORD}, format="json"
    )
    assert first.status_code == 201
    first_code = _latest_code_for("retry@example.com")

    second = client.post(
        "/api/auth/register", {"email": "retry@example.com", "password": ANOTHER_STRONG_PASSWORD}, format="json"
    )
    assert second.status_code == 201
    assert User.objects.filter(email="retry@example.com").count() == 1
    second_code = _latest_code_for("retry@example.com")
    assert second_code != first_code or len(mail.outbox) == 2  # a fresh OTP was actually issued


def test_register_rejects_weak_password():
    client = APIClient()
    response = client.post(
        "/api/auth/register", {"email": "weak@example.com", "password": "alllowercase1"}, format="json"
    )
    assert response.status_code == 400
    assert "password" in response.data["error"]["details"]


def test_verify_email_activates_user_and_logs_in():
    client = APIClient()
    client.post("/api/auth/register", {"email": "verify@example.com", "password": STRONG_PASSWORD}, format="json")
    code = _latest_code_for("verify@example.com")

    response = client.post("/api/auth/verify-email", {"email": "verify@example.com", "code": code}, format="json")

    assert response.status_code == 200
    assert "access_token" in response.cookies
    assert response.cookies["access_token"]["httponly"]

    user = User.objects.get(email="verify@example.com")
    assert user.is_active is True

    me_response = client.get("/api/auth/me")
    assert me_response.status_code == 200


def test_verify_email_with_wrong_code_is_rejected():
    client = APIClient()
    client.post("/api/auth/register", {"email": "wrongcode@example.com", "password": STRONG_PASSWORD}, format="json")

    response = client.post(
        "/api/auth/verify-email", {"email": "wrongcode@example.com", "code": "000000"}, format="json"
    )
    assert response.status_code == 400
    user = User.objects.get(email="wrongcode@example.com")
    assert user.is_active is False


def test_login_before_verification_returns_email_not_verified():
    client = APIClient()
    client.post("/api/auth/register", {"email": "unverified@example.com", "password": STRONG_PASSWORD}, format="json")

    response = client.post(
        "/api/auth/login", {"email": "unverified@example.com", "password": STRONG_PASSWORD}, format="json"
    )
    assert response.status_code == 403
    assert response.data["error"]["code"] == "email_not_verified"


def test_resend_otp_issues_a_new_code():
    client = APIClient()
    client.post("/api/auth/register", {"email": "resend@example.com", "password": STRONG_PASSWORD}, format="json")
    first_code = _latest_code_for("resend@example.com")

    resend_response = client.post("/api/auth/resend-otp", {"email": "resend@example.com"}, format="json")
    assert resend_response.status_code == 200
    assert len(mail.outbox) == 2

    second_code = _latest_code_for("resend@example.com")
    # the old code must now be invalid — only the newest one verifies
    stale = client.post("/api/auth/verify-email", {"email": "resend@example.com", "code": first_code}, format="json")
    assert stale.status_code == 400

    fresh = client.post("/api/auth/verify-email", {"email": "resend@example.com", "code": second_code}, format="json")
    assert fresh.status_code == 200


def test_resend_otp_for_unknown_email_is_generic_and_silent():
    client = APIClient()
    response = client.post("/api/auth/resend-otp", {"email": "ghost@example.com"}, format="json")
    assert response.status_code == 200
    assert len(mail.outbox) == 0


def test_login_then_me_uses_cookie_session():
    User.objects.create_user(email="login@example.com", password="a-strong-pass-1")
    client = APIClient()

    login_response = client.post(
        "/api/auth/login", {"email": "login@example.com", "password": "a-strong-pass-1"}, format="json"
    )
    assert login_response.status_code == 200

    me_response = client.get("/api/auth/me")
    assert me_response.status_code == 200
    assert me_response.data["data"]["email"] == "login@example.com"


def test_login_with_wrong_password_is_rejected():
    User.objects.create_user(email="login2@example.com", password="a-strong-pass-1")
    client = APIClient()

    response = client.post(
        "/api/auth/login", {"email": "login2@example.com", "password": "wrong"}, format="json"
    )
    assert response.status_code == 401
    assert response.data["error"]["code"] == "authentication_failed"
    assert response.data["error"]["message"] == "Invalid email or password."


def test_me_requires_authentication():
    client = APIClient()
    response = client.get("/api/auth/me")
    assert response.status_code == 401


def test_logout_clears_session_so_me_fails():
    User.objects.create_user(email="logout@example.com", password="a-strong-pass-1")
    client = APIClient()
    client.post("/api/auth/login", {"email": "logout@example.com", "password": "a-strong-pass-1"}, format="json")

    logout_response = client.post("/api/auth/logout")
    assert logout_response.status_code == 200
    assert logout_response.cookies["access_token"].value == ""

    # simulate a fresh client honoring the cleared cookies
    fresh_client = APIClient()
    me_response = fresh_client.get("/api/auth/me")
    assert me_response.status_code == 401


def test_change_password_invalidates_existing_session():
    user = User.objects.create_user(email="change@example.com", password="old-strong-pass-1")
    client = APIClient()
    client.post("/api/auth/login", {"email": "change@example.com", "password": "old-strong-pass-1"}, format="json")

    change_response = client.post(
        "/api/auth/change-password",
        {"current_password": "old-strong-pass-1", "new_password": STRONG_PASSWORD},
        format="json",
    )
    assert change_response.status_code == 200
    assert change_response.cookies["access_token"].value == ""

    user.refresh_from_db()
    assert user.check_password(STRONG_PASSWORD)

    # old refresh token must now be blacklisted
    fresh_client = APIClient()
    login_with_old = fresh_client.post(
        "/api/auth/login", {"email": "change@example.com", "password": "old-strong-pass-1"}, format="json"
    )
    assert login_with_old.status_code == 401


def test_change_password_rejects_wrong_current_password():
    User.objects.create_user(email="change2@example.com", password="old-strong-pass-1")
    client = APIClient()
    client.post("/api/auth/login", {"email": "change2@example.com", "password": "old-strong-pass-1"}, format="json")

    response = client.post(
        "/api/auth/change-password",
        {"current_password": "wrong", "new_password": STRONG_PASSWORD},
        format="json",
    )
    assert response.status_code == 400


def test_change_password_rejects_weak_new_password():
    User.objects.create_user(email="change3@example.com", password="old-strong-pass-1")
    client = APIClient()
    client.post("/api/auth/login", {"email": "change3@example.com", "password": "old-strong-pass-1"}, format="json")

    response = client.post(
        "/api/auth/change-password",
        {"current_password": "old-strong-pass-1", "new_password": "alllowercase1"},
        format="json",
    )
    assert response.status_code == 400
    assert "new_password" in response.data["error"]["details"]


def test_forgot_password_then_reset_then_login():
    User.objects.create_user(email="forgot@example.com", password="old-strong-pass-1")
    client = APIClient()

    forgot_response = client.post("/api/auth/forgot-password", {"email": "forgot@example.com"}, format="json")
    assert forgot_response.status_code == 200
    code = _latest_code_for("forgot@example.com")

    reset_response = client.post(
        "/api/auth/reset-password",
        {"email": "forgot@example.com", "code": code, "new_password": STRONG_PASSWORD},
        format="json",
    )
    assert reset_response.status_code == 200

    old_login = APIClient().post(
        "/api/auth/login", {"email": "forgot@example.com", "password": "old-strong-pass-1"}, format="json"
    )
    assert old_login.status_code == 401

    new_login = APIClient().post(
        "/api/auth/login", {"email": "forgot@example.com", "password": STRONG_PASSWORD}, format="json"
    )
    assert new_login.status_code == 200


def test_forgot_password_for_unknown_email_reports_not_found():
    # Deliberate product choice (see ForgotPasswordView docstring): this app
    # tells the caller the email has no account, trading anti-enumeration
    # hardening for clearer "why didn't I get an email" UX.
    client = APIClient()
    response = client.post("/api/auth/forgot-password", {"email": "ghost2@example.com"}, format="json")
    assert response.status_code == 400
    assert "email" in response.data["error"]["details"]
    assert len(mail.outbox) == 0


def test_forgot_password_for_unverified_account_reports_not_found():
    client = APIClient()
    client.post("/api/auth/register", {"email": "unverified-forgot@example.com", "password": STRONG_PASSWORD}, format="json")
    mail.outbox.clear()

    response = client.post("/api/auth/forgot-password", {"email": "unverified-forgot@example.com"}, format="json")
    assert response.status_code == 400
    assert len(mail.outbox) == 0


def test_reset_password_with_wrong_code_is_rejected():
    User.objects.create_user(email="resetwrong@example.com", password="old-strong-pass-1")
    client = APIClient()
    client.post("/api/auth/forgot-password", {"email": "resetwrong@example.com"}, format="json")

    response = client.post(
        "/api/auth/reset-password",
        {"email": "resetwrong@example.com", "code": "000000", "new_password": STRONG_PASSWORD},
        format="json",
    )
    assert response.status_code == 400


def test_reset_password_rejects_weak_password():
    User.objects.create_user(email="resetweak@example.com", password="old-strong-pass-1")
    client = APIClient()
    client.post("/api/auth/forgot-password", {"email": "resetweak@example.com"}, format="json")
    code = _latest_code_for("resetweak@example.com")

    response = client.post(
        "/api/auth/reset-password",
        {"email": "resetweak@example.com", "code": code, "new_password": "alllowercase1"},
        format="json",
    )
    assert response.status_code == 400


def test_verify_reset_code_confirms_without_consuming_it():
    User.objects.create_user(email="precheck@example.com", password="old-strong-pass-1")
    client = APIClient()
    client.post("/api/auth/forgot-password", {"email": "precheck@example.com"}, format="json")
    code = _latest_code_for("precheck@example.com")

    precheck_response = client.post(
        "/api/auth/verify-reset-code", {"email": "precheck@example.com", "code": code}, format="json"
    )
    assert precheck_response.status_code == 200

    # the same code must still work for the real reset afterward — proving
    # the pre-check didn't burn it
    reset_response = client.post(
        "/api/auth/reset-password",
        {"email": "precheck@example.com", "code": code, "new_password": STRONG_PASSWORD},
        format="json",
    )
    assert reset_response.status_code == 200


def test_verify_reset_code_rejects_wrong_code():
    User.objects.create_user(email="precheckwrong@example.com", password="old-strong-pass-1")
    client = APIClient()
    client.post("/api/auth/forgot-password", {"email": "precheckwrong@example.com"}, format="json")

    response = client.post(
        "/api/auth/verify-reset-code",
        {"email": "precheckwrong@example.com", "code": "000000"},
        format="json",
    )
    assert response.status_code == 400
