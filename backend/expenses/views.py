import calendar
from datetime import date, timedelta

from django.conf import settings
from django.db.models import Case, IntegerField, Q, Sum, Count, Value, When
from django.db.models.functions import TruncDay, TruncMonth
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


_DEFAULT_WINDOW_START = {
    "daily": lambda today: today - timedelta(days=29),  # last 30 days
    "weekly": lambda today: _months_ago(today, 2),  # last 3 months, each split into 4 buckets below
    "monthly": lambda today: _months_ago(today, 5),  # last 6 months
}
# "Weekly" isn't an ISO Monday-Sunday week (which can straddle two months and
# produce an uneven number of bars per month) — it's each calendar month
# split into 4 fixed buckets: days 1-7, 8-14, 15-21, and 22-through-end.
_MONTH_QUARTER_DAYS = (1, 8, 15, 22)
_QUARTER_INDEX_CASE = Case(
    When(date__day__lte=7, then=Value(1)),
    When(date__day__lte=14, then=Value(2)),
    When(date__day__lte=21, then=Value(3)),
    default=Value(4),
    output_field=IntegerField(),
)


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

    Every monetary figure here is either grouped BY currency (safe to
    compute across mixed currencies, since nothing is summed across units —
    `by_currency`/`monthly_by_currency`/`weekly_by_currency`/
    `top_category_by_currency`/`biggest_expense_by_currency`) or is a pure
    count with no currency at all (`frequent_category`). Nothing here ever
    blends a $10 expense and a €10 expense into one number. `by_category`
    (feeding the category pie chart) is the one exception — a pie chart's
    slice sizes are only meaningful in one unit, so it resolves to a single
    "reporting currency": `currency` if that filter is given, else
    `settings.BASE_CURRENCY`. The currency pie chart's onClick is what lets
    the frontend pick which currency that one reflects.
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

        # Pure count, no amounts involved — safe across every currency at
        # once, so this is one plain answer rather than a per-currency list.
        frequent_row = (
            scoped_qs.values("category_id", "category__name").annotate(count=Count("id")).order_by("-count").first()
        )
        frequent_category = (
            {"category_id": frequent_row["category_id"], "category_name": frequent_row["category__name"], "count": frequent_row["count"]}
            if frequent_row
            else None
        )

        # The top category per currency, in one query: ordering by
        # (currency, -total) means the first row seen for each currency is
        # that currency's top category.
        top_category_by_currency = []
        seen_currencies = set()
        for row in (
            scoped_qs.values("currency", "category_id", "category__name")
            .annotate(total=Sum("amount"))
            .order_by("currency", "-total")
        ):
            if row["currency"] in seen_currencies:
                continue
            seen_currencies.add(row["currency"])
            top_category_by_currency.append(
                {
                    "currency": row["currency"],
                    "category_id": row["category_id"],
                    "category_name": row["category__name"],
                    "total": row["total"],
                }
            )
        top_category_by_currency.sort(key=lambda row: row["total"], reverse=True)

        # One small query per currency actually present (bounded by how many
        # distinct currencies a user really uses — a handful at most, not by
        # row count, and each hits the (user, currency) index) rather than a
        # window-function subquery, for the single biggest expense in each.
        # (A Postgres `DISTINCT ON` would do this in one query, but that's a
        # Postgres-only construct — not worth the portability loss to shave
        # a handful of already-indexed, sub-millisecond queries.)
        biggest_expense_by_currency = []
        for row in by_currency:
            biggest = (
                scoped_qs.filter(currency=row["currency"])
                .select_related("category")
                .order_by("-amount")
                .values("id", "amount", "description", "category__name", "date")
                .first()
            )
            if biggest:
                biggest_expense_by_currency.append(
                    {
                        "currency": row["currency"],
                        "id": biggest["id"],
                        "amount": biggest["amount"],
                        "description": biggest["description"],
                        "category_name": biggest["category__name"],
                        "date": biggest["date"].isoformat(),
                    }
                )

        granularity = filters["granularity"]
        trend_start = filters.get("date_from") or _DEFAULT_WINDOW_START[granularity](today)
        # Weekly defaults to the *whole* current month (not cut off at
        # today) so its final 4 buckets are always complete — otherwise
        # "last 3 months" would be short a bucket or two early in a month.
        default_end = _month_end(today) if granularity == "weekly" else today
        trend_end = filters.get("date_to") or default_end

        if granularity == "daily":
            # Sparse on purpose: a day with no expense just isn't a bar,
            # rather than padding a 30-bar chart mostly full of zeros.
            trend = [
                {"period": row["period"], "total": row["total"]}
                for row in money_qs.filter(date__gte=trend_start, date__lte=trend_end)
                .annotate(period=TruncDay("date"))
                .values("period")
                .annotate(total=Sum("amount"))
                .order_by("period")
            ]
        elif granularity == "weekly":
            # Each calendar month split into 4 fixed buckets (days 1-7,
            # 8-14, 15-21, 22-end) rather than ISO Monday-Sunday weeks,
            # which straddle month boundaries and produce an uneven bar
            # count per month. Grouped in the DB by (month, quarter-index),
            # then zero-filled in Python to a bucket start date.
            totals_by_bucket = {}
            for row in (
                money_qs.filter(date__gte=trend_start, date__lte=trend_end)
                .annotate(month=TruncMonth("date"), quarter=_QUARTER_INDEX_CASE)
                .values("month", "quarter")
                .annotate(total=Sum("amount"))
            ):
                bucket_start = row["month"].replace(day=_MONTH_QUARTER_DAYS[row["quarter"] - 1])
                totals_by_bucket[bucket_start] = row["total"]
            trend = [
                {"period": period, "total": totals_by_bucket.get(period, 0)}
                for period in _generate_month_quarters(trend_start, trend_end)
            ]
        else:
            # Zero-filled: "the last 6 months" should read as a complete,
            # gapless timeline — every month in the window gets a bucket
            # even at $0.
            totals_by_period = {
                row["period"]: row["total"]
                for row in money_qs.filter(date__gte=trend_start, date__lte=trend_end)
                .annotate(period=TruncMonth("date"))
                .values("period")
                .annotate(total=Sum("amount"))
            }
            trend = [
                {"period": period, "total": totals_by_period.get(period, 0)}
                for period in _generate_periods(trend_start, trend_end)
            ]

        return Response(
            {
                "base_currency": reporting_currency,
                "expense_count": expense_count,
                "by_category": by_category,
                "by_currency": by_currency,
                "monthly_by_currency": monthly_by_currency,
                "weekly_by_currency": weekly_by_currency,
                "top_category_by_currency": top_category_by_currency,
                "frequent_category": frequent_category,
                "biggest_expense_by_currency": biggest_expense_by_currency,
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


def _month_end(d: date) -> date:
    return d.replace(day=calendar.monthrange(d.year, d.month)[1])


def _next_month(d: date) -> date:
    return (d.replace(day=28) + timedelta(days=4)).replace(day=1)


def _generate_periods(start: date, end: date) -> list[date]:
    """Every month start in [start, end] — for the zero-filled monthly
    trend. (Daily stays sparse; weekly has its own _generate_month_quarters,
    since its buckets aren't plain calendar-month steps.)"""
    periods = []
    cursor = start.replace(day=1)
    while cursor <= end:
        periods.append(cursor)
        cursor = _next_month(cursor)
    return periods


def _generate_month_quarters(start: date, end: date) -> list[date]:
    """Every (days 1-7 / 8-14 / 15-21 / 22-end) bucket start that overlaps
    [start, end], aligned the same way _QUARTER_INDEX_CASE groups them in
    the DB query — so a zero-fill lines up exactly with what it returned."""
    periods = []
    cursor = start.replace(day=1)
    while cursor <= end:
        for day in _MONTH_QUARTER_DAYS:
            bucket_start = cursor.replace(day=day)
            if _period_end(bucket_start, "weekly") >= start and bucket_start <= end:
                periods.append(bucket_start)
        cursor = _next_month(cursor)
    return periods


def _period_end(period_start: date, granularity: str) -> date:
    if granularity == "daily":
        return period_start
    if granularity == "weekly":
        return _month_end(period_start) if period_start.day == 22 else period_start + timedelta(days=6)
    return _month_end(period_start)
