import calendar
from datetime import date, timedelta

from django.conf import settings
from django.db.models import Q, Sum, Count
from django.db.models.functions import TruncDay, TruncMonth, TruncWeek
from django.utils import timezone
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import mixins, viewsets
from rest_framework.decorators import action
from rest_framework.filters import SearchFilter
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from core.filters import AliasingOrderingFilter
from core.views import EnvelopeMixin
from core.viewsets import UserScopedModelViewSet

from .filters import ExpenseFilter
from .models import Category, Expense
from .serializers import BulkDeleteSerializer, CategorySerializer, DashboardQuerySerializer, ExpenseSerializer


class CategoryViewSet(EnvelopeMixin, mixins.ListModelMixin, mixins.CreateModelMixin, viewsets.GenericViewSet):
    """Every user sees the shared defaults plus their own custom categories."""

    serializer_class = CategorySerializer
    filter_backends = []  # small, fixed-ish list — filtering/search/pagination add no value here
    pagination_class = None

    def get_queryset(self):
        return Category.objects.filter(Q(is_default=True) | Q(owner=self.request.user))

    def perform_create(self, serializer):
        serializer.save(owner=self.request.user)


class ExpenseViewSet(UserScopedModelViewSet):
    serializer_class = ExpenseSerializer
    filterset_class = ExpenseFilter
    filter_backends = [DjangoFilterBackend, SearchFilter, AliasingOrderingFilter]
    search_fields = ["description"]
    # Explicit allow-list (never all fields) prevents sorting by an arbitrary
    # column; "category" is exposed to clients but actually orders by the
    # category's name, not its internal id (see AliasingOrderingFilter).
    ordering_fields = ["date", "amount", "created_at", "description", "category"]
    ordering_field_aliases = {"category": "category__name"}
    ordering = ["-date", "-created_at"]

    def get_queryset(self):
        return Expense.objects.select_related("category").filter(user=self.request.user)

    @action(detail=False, methods=["post"], url_path="bulk-delete")
    def bulk_delete(self, request):
        serializer = BulkDeleteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        # get_queryset() is already scoped to request.user, so this can only
        # ever delete the caller's own rows regardless of which ids are sent.
        deleted_count, _ = self.get_queryset().filter(id__in=serializer.validated_data["ids"]).delete()
        return Response({"deleted_count": deleted_count})


_TRUNC_FOR_GRANULARITY = {"daily": TruncDay, "weekly": TruncWeek, "monthly": TruncMonth}
_DEFAULT_WINDOW_START = {
    "daily": lambda today: today - timedelta(days=29),  # last 30 days
    "weekly": lambda today: today - timedelta(weeks=12),  # last ~12 weeks
    "monthly": lambda today: _months_ago(today, 5),  # last 6 months
}


def _group_by_currency(qs):
    """Grouped BY currency (never summed across), so this is safe to compute
    even when `qs` spans multiple currencies — unlike a single Sum()."""
    return [
        {"currency": row["currency"], "total": row["total"], "count": row["count"]}
        for row in qs.values("currency").annotate(total=Sum("amount"), count=Count("id")).order_by("-total")
    ]


class DashboardView(EnvelopeMixin, APIView):
    """
    All figures come from a small, fixed number of aggregate SQL queries
    (aggregate()/annotate()) scoped to the (user, date) index — never by
    pulling every expense row into Python and summing in application code.

    Every chart on the frontend is clickable to drill into the whole
    dashboard: `category`/`currency`/`date_from`/`date_to` query params here
    narrow every figure at once (see DashboardQuerySerializer).

    `by_currency`/`monthly_by_currency`/`weekly_by_currency` show every
    currency the user actually has, each as its own honest total — never
    blended together, since adding a $10 expense to a €10 expense as if
    they were the same unit would be wrong. `by_category`/`top_category`/
    `frequent_category`/`biggest_expense` are inherently single-answer
    rankings, so they still resolve to one "reporting currency" — `currency`
    if that filter is given, else `settings.BASE_CURRENCY` — with
    `other_currency_count` reporting how many (already category/date-
    filtered) expenses that leaves out of just those cards.
    """

    permission_classes = [IsAuthenticated]

    def get(self, request):
        query = DashboardQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        filters = query.validated_data

        today = timezone.now().date()
        month_start = today.replace(day=1)
        week_start = today - timedelta(days=today.weekday())  # Monday

        # category/date_from/date_to/currency all narrow this — the base for
        # every figure below, monetary or not.
        scoped_qs = Expense.objects.filter(user=request.user)
        if "category" in filters:
            scoped_qs = scoped_qs.filter(category_id=filters["category"])
        if "date_from" in filters:
            scoped_qs = scoped_qs.filter(date__gte=filters["date_from"])
        if "date_to" in filters:
            scoped_qs = scoped_qs.filter(date__lte=filters["date_to"])
        if "currency" in filters:
            scoped_qs = scoped_qs.filter(currency=filters["currency"])

        reporting_currency = filters.get("currency", settings.BASE_CURRENCY)
        money_qs = scoped_qs.filter(currency=reporting_currency)
        other_currency_count = scoped_qs.exclude(currency=reporting_currency).count()

        expense_count = scoped_qs.count()
        by_currency = _group_by_currency(scoped_qs)
        monthly_by_currency = _group_by_currency(scoped_qs.filter(date__gte=month_start))
        weekly_by_currency = _group_by_currency(scoped_qs.filter(date__gte=week_start))

        by_category = [
            {
                "category_id": row["category_id"],
                "category_name": row["category__name"],
                "total": row["total"],
                "count": row["count"],
            }
            for row in money_qs.values("category_id", "category__name")
            .annotate(total=Sum("amount"), count=Count("id"))
            .order_by("-total")
        ]
        # Both derived from the same small by_category list already fetched
        # above — no extra query for either.
        top_category = by_category[0] if by_category else None
        frequent_category = max(by_category, key=lambda row: row["count"]) if by_category else None

        biggest_expense = (
            money_qs.select_related("category")
            .order_by("-amount")
            .values("id", "amount", "description", "category__name", "date")
            .first()
        )

        granularity = filters["granularity"]
        trend_start = filters.get("date_from") or _DEFAULT_WINDOW_START[granularity](today)
        trend_end = filters.get("date_to") or today
        trunc = _TRUNC_FOR_GRANULARITY[granularity]
        trend = list(
            money_qs.filter(date__gte=trend_start, date__lte=trend_end)
            .annotate(period=trunc("date"))
            .values("period")
            .annotate(total=Sum("amount"))
            .order_by("period")
        )

        return Response(
            {
                "base_currency": reporting_currency,
                "other_currency_count": other_currency_count,
                "expense_count": expense_count,
                "by_category": by_category,
                "by_currency": by_currency,
                "monthly_by_currency": monthly_by_currency,
                "weekly_by_currency": weekly_by_currency,
                "top_category": top_category,
                "frequent_category": frequent_category,
                "biggest_expense": (
                    {
                        "id": biggest_expense["id"],
                        "amount": biggest_expense["amount"],
                        "description": biggest_expense["description"],
                        "category_name": biggest_expense["category__name"],
                        "date": biggest_expense["date"].isoformat(),
                    }
                    if biggest_expense
                    else None
                ),
                "trend": {
                    "granularity": granularity,
                    "points": [
                        {
                            "period": row["period"].isoformat(),
                            "period_end": _period_end(row["period"], granularity).isoformat(),
                            "total": row["total"],
                        }
                        for row in trend
                    ],
                },
            }
        )


def _months_ago(today: date, n: int) -> date:
    month_index = today.month - 1 - n
    year = today.year + month_index // 12
    month = month_index % 12 + 1
    return date(year, month, 1)


def _period_end(period_start: date, granularity: str) -> date:
    if granularity == "daily":
        return period_start
    if granularity == "weekly":
        return period_start + timedelta(days=6)
    last_day = calendar.monthrange(period_start.year, period_start.month)[1]
    return period_start.replace(day=last_day)
