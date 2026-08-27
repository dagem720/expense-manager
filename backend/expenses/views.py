from datetime import date, timedelta

from django.db.models import Q, Sum, Count
from django.db.models.functions import TruncMonth
from django.utils import timezone
from rest_framework import mixins, viewsets
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from core.views import EnvelopeMixin
from core.viewsets import UserScopedModelViewSet

from .filters import ExpenseFilter
from .models import Category, Expense
from .serializers import CategorySerializer, ExpenseSerializer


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
    search_fields = ["description"]
    ordering_fields = ["date", "amount", "created_at"]
    ordering = ["-date", "-created_at"]

    def get_queryset(self):
        return Expense.objects.select_related("category").filter(user=self.request.user)


class DashboardView(EnvelopeMixin, APIView):
    """
    All figures come from a small, fixed number of aggregate SQL queries
    (aggregate()/annotate()) scoped to the (user, date) index — never by
    pulling every expense row into Python and summing in application code.
    """

    permission_classes = [IsAuthenticated]

    def get(self, request):
        base_qs = Expense.objects.filter(user=request.user)
        today = timezone.now().date()
        month_start = today.replace(day=1)
        week_start = today - timedelta(days=today.weekday())  # Monday

        totals = base_qs.aggregate(total_amount=Sum("amount"), total_count=Count("id"))
        monthly_total = (
            base_qs.filter(date__gte=month_start).aggregate(amount=Sum("amount"))["amount"] or 0
        )
        weekly_total = base_qs.filter(date__gte=week_start).aggregate(amount=Sum("amount"))["amount"] or 0

        by_category = [
            {
                "category_id": row["category_id"],
                "category_name": row["category__name"],
                "total": row["total"],
                "count": row["count"],
            }
            for row in base_qs.values("category_id", "category__name")
            .annotate(total=Sum("amount"), count=Count("id"))
            .order_by("-total")
        ]
        # Both derived from the same small by_category list already fetched
        # above — no extra query for either.
        top_category = by_category[0] if by_category else None
        frequent_category = max(by_category, key=lambda row: row["count"]) if by_category else None

        biggest_expense = (
            base_qs.select_related("category")
            .order_by("-amount")
            .values("id", "amount", "description", "category__name", "date")
            .first()
        )

        monthly_trend = list(
            base_qs.filter(date__gte=_months_ago(today, 5))
            .annotate(month=TruncMonth("date"))
            .values("month")
            .annotate(total=Sum("amount"))
            .order_by("month")
        )

        return Response(
            {
                "total_expenses": totals["total_amount"] or 0,
                "expense_count": totals["total_count"] or 0,
                "monthly_expenses": monthly_total,
                "weekly_expenses": weekly_total,
                "by_category": by_category,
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
                "monthly_trend": [
                    {"month": row["month"].isoformat(), "total": row["total"]} for row in monthly_trend
                ],
            }
        )


def _months_ago(today: date, n: int) -> date:
    month_index = today.month - 1 - n
    year = today.year + month_index // 12
    month = month_index % 12 + 1
    return date(year, month, 1)
