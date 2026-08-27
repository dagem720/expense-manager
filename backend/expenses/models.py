from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models

# (ISO 4217 code, display label) — kept small and common rather than the
# full ISO list, since it's rendered as a dropdown at expense-creation time.
CURRENCY_CHOICES = [
    ("USD", "US Dollar (USD)"),
    ("EUR", "Euro (EUR)"),
    ("GBP", "British Pound (GBP)"),
    ("JPY", "Japanese Yen (JPY)"),
    ("CAD", "Canadian Dollar (CAD)"),
    ("AUD", "Australian Dollar (AUD)"),
    ("CHF", "Swiss Franc (CHF)"),
    ("CNY", "Chinese Yuan (CNY)"),
    ("INR", "Indian Rupee (INR)"),
    ("ETB", "Ethiopian Birr (ETB)"),
    ("KES", "Kenyan Shilling (KES)"),
    ("NGN", "Nigerian Naira (NGN)"),
    ("ZAR", "South African Rand (ZAR)"),
    ("MXN", "Mexican Peso (MXN)"),
    ("BRL", "Brazilian Real (BRL)"),
]
CURRENCY_CODES = [code for code, _ in CURRENCY_CHOICES]


class Category(models.Model):
    """Fixed default categories (Food, Travel, Bills, ...) are seeded via a
    data migration and shared by everyone; a user may also add their own."""

    name = models.CharField(max_length=100)
    is_default = models.BooleanField(default=False)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        related_name="custom_categories",
        on_delete=models.CASCADE,
        help_text="Null for global default categories.",
    )

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(fields=["owner", "name"], name="unique_category_name_per_owner"),
        ]

    def __str__(self):
        return self.name


class Expense(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, related_name="expenses", on_delete=models.CASCADE
    )
    category = models.ForeignKey(
        Category, related_name="expenses", on_delete=models.PROTECT
    )
    amount = models.DecimalField(
        max_digits=12, decimal_places=2, validators=[MinValueValidator(0.01)]
    )
    currency = models.CharField(max_length=3, choices=CURRENCY_CHOICES, default="USD")
    date = models.DateField()
    description = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-date", "-created_at"]
        indexes = [
            # Every dashboard aggregate and list-with-date-filter query is
            # keyed off (user, date) — this is the index that keeps those
            # fast as row counts grow.
            models.Index(fields=["user", "date"], name="expense_user_date_idx"),
            # The dashboard also filters/groups by category and by currency
            # (category drill-down, per-currency breakdowns) — these keep
            # those paths off a full per-user table scan too.
            models.Index(fields=["user", "category"], name="expense_user_category_idx"),
            models.Index(fields=["user", "currency"], name="expense_user_currency_idx"),
        ]

    def __str__(self):
        return f"{self.description or self.category} — {self.amount}"
