from datetime import timedelta

from django.db.models import Q
from django.utils import timezone
from rest_framework import serializers

from .models import CURRENCY_CODES, Category, Expense


class CategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = ("id", "name", "is_default")
        read_only_fields = ("is_default",)

    def create(self, validated_data):
        validated_data["owner"] = self.context["request"].user
        return super().create(validated_data)


class ExpenseSerializer(serializers.ModelSerializer):
    category_name = serializers.CharField(source="category.name", read_only=True)

    class Meta:
        model = Expense
        fields = (
            "id",
            "amount",
            "currency",
            "date",
            "description",
            "category",
            "category_name",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "created_at", "updated_at")

    def validate_amount(self, value):
        if value <= 0:
            raise serializers.ValidationError("Amount must be greater than zero.")
        return value

    def validate_date(self, value):
        if value > timezone.now().date() + timedelta(days=1):
            raise serializers.ValidationError("Date cannot be in the future.")
        return value

    def validate_category(self, value):
        request = self.context["request"]
        visible = Category.objects.filter(Q(is_default=True) | Q(owner=request.user))
        if not visible.filter(pk=value.pk).exists():
            raise serializers.ValidationError("Select a valid category.")
        return value


class BulkDeleteSerializer(serializers.Serializer):
    ids = serializers.ListField(
        child=serializers.IntegerField(min_value=1), allow_empty=False, max_length=500
    )


class DashboardQuerySerializer(serializers.Serializer):
    """Every dashboard figure can be drilled into by clicking a chart
    segment on the frontend, which re-requests /api/dashboard with these
    as query params — so the same filtering applies everywhere at once."""

    category = serializers.IntegerField(required=False, min_value=1)
    currency = serializers.ChoiceField(choices=CURRENCY_CODES, required=False)
    date_from = serializers.DateField(required=False)
    date_to = serializers.DateField(required=False)
    granularity = serializers.ChoiceField(choices=["daily", "weekly", "monthly"], required=False, default="monthly")
