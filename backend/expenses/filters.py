import django_filters

from .models import Expense


class ExpenseFilter(django_filters.FilterSet):
    category = django_filters.NumberFilter(field_name="category_id")
    date_from = django_filters.DateFilter(field_name="date", lookup_expr="gte")
    date_to = django_filters.DateFilter(field_name="date", lookup_expr="lte")

    class Meta:
        model = Expense
        fields = ["category", "date_from", "date_to"]
