import secrets
from datetime import timedelta

from django.contrib.auth.hashers import check_password, make_password
from django.core.mail import send_mail
from django.utils import timezone

from .models import EmailOTP

OTP_TTL_MINUTES = 10

_SUBJECTS = {
    EmailOTP.PURPOSE_VERIFY_EMAIL: "Verify your email — Expense Manager",
    EmailOTP.PURPOSE_PASSWORD_RESET: "Reset your password — Expense Manager",
}

_BODIES = {
    EmailOTP.PURPOSE_VERIFY_EMAIL: (
        "Your Expense Manager verification code is {code}. It expires in "
        f"{OTP_TTL_MINUTES} minutes. If you didn't request this, ignore this email."
    ),
    EmailOTP.PURPOSE_PASSWORD_RESET: (
        "Your Expense Manager password reset code is {code}. It expires in "
        f"{OTP_TTL_MINUTES} minutes. If you didn't request this, ignore this email."
    ),
}


def generate_otp(user, purpose: str) -> None:
    """Invalidates any prior unused code for this (user, purpose), issues a
    fresh 6-digit one, and emails it. The raw code is never persisted.

    This send is synchronous (real SMTP latency included) by design: a
    background thread here would race the request/response cycle against
    delivery with no way to report a failure back, and would silently
    de-sync from tests asserting on `django.core.mail.outbox` right after
    the call returns. The right place to stop one slow email from blocking
    *other* users' requests is the WSGI server, not ad-hoc threading in
    application code — see the `gthread` worker class in the production
    gunicorn command (backend/Dockerfile), where a request blocked on SMTP
    I/O yields its worker's other threads to different requests instead of
    stalling the whole process.
    """
    EmailOTP.objects.filter(user=user, purpose=purpose, is_used=False).delete()

    code = f"{secrets.randbelow(1_000_000):06d}"
    EmailOTP.objects.create(
        user=user,
        purpose=purpose,
        code_hash=make_password(code),
        expires_at=timezone.now() + timedelta(minutes=OTP_TTL_MINUTES),
    )

    send_mail(
        subject=_SUBJECTS[purpose],
        message=_BODIES[purpose].format(code=code),
        from_email=None,  # falls back to settings.DEFAULT_FROM_EMAIL
        recipient_list=[user.email],
    )


def verify_otp(user, purpose: str, code: str, consume: bool = True) -> bool:
    """Checks `code` against the latest unused, unexpired OTP for (user,
    purpose). Marks it used on success so it can't be replayed — unless
    `consume=False`, for a "does this code look right" pre-check (e.g. the
    reset-password flow confirming the code before asking for a new
    password) that shouldn't burn the code before the real action happens."""
    otp = (
        EmailOTP.objects.filter(user=user, purpose=purpose, is_used=False)
        .order_by("-created_at")
        .first()
    )
    if otp is None or otp.expires_at < timezone.now():
        return False
    if not check_password(code, otp.code_hash):
        return False

    if consume:
        otp.is_used = True
        otp.save(update_fields=["is_used"])
    return True
