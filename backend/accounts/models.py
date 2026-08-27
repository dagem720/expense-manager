from django.contrib.auth.models import AbstractUser
from django.conf import settings
from django.db import models

from .managers import UserManager


class User(AbstractUser):
    """Email-based user. Swapping the identity field later (after real data
    exists) is painful, so this is set up correctly from the first migration.

    `is_active` doubles as "email verified": registration creates the user
    inactive, and verify-email flips it on. SimpleJWT already refuses to
    authenticate an inactive user, so this is enforced everywhere for free.
    """

    username = None
    email = models.EmailField(unique=True)
    first_name = models.CharField(max_length=150, blank=True)
    last_name = models.CharField(max_length=150, blank=True)

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = []

    objects = UserManager()

    def __str__(self):
        return self.email


class EmailOTP(models.Model):
    """One-time codes emailed for both email verification and password
    reset — same expiry/hash/lookup mechanics either way, so one model
    with a `purpose` covers both instead of duplicating the logic."""

    PURPOSE_VERIFY_EMAIL = "verify_email"
    PURPOSE_PASSWORD_RESET = "password_reset"
    PURPOSE_CHOICES = [
        (PURPOSE_VERIFY_EMAIL, "Verify email"),
        (PURPOSE_PASSWORD_RESET, "Password reset"),
    ]

    user = models.ForeignKey(settings.AUTH_USER_MODEL, related_name="otps", on_delete=models.CASCADE)
    purpose = models.CharField(max_length=20, choices=PURPOSE_CHOICES)
    code_hash = models.CharField(max_length=128)
    expires_at = models.DateTimeField()
    is_used = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=["user", "purpose", "is_used"])]

    def __str__(self):
        return f"{self.purpose} OTP for {self.user_id}"
