import re

from django.core.exceptions import ValidationError


class StrongPasswordValidator:
    """Requires at least one uppercase letter, one lowercase letter, one
    digit, and one symbol — on top of Django's built-in length/common-
    password/similarity validators already configured alongside this one."""

    def validate(self, password, user=None):
        errors = []
        if not re.search(r"[A-Z]", password):
            errors.append("Password must contain at least one uppercase letter.")
        if not re.search(r"[a-z]", password):
            errors.append("Password must contain at least one lowercase letter.")
        if not re.search(r"\d", password):
            errors.append("Password must contain at least one number.")
        if not re.search(r"[^\w\s]", password):
            errors.append("Password must contain at least one symbol.")
        if errors:
            raise ValidationError(errors, code="password_not_strong")

    def get_help_text(self):
        return "Your password must contain an uppercase letter, a lowercase letter, a number, and a symbol."
