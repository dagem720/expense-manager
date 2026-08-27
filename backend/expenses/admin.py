from django.contrib import admin

from .models import Category, Expense


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "is_default", "owner")
    list_filter = ("is_default",)
    search_fields = ("name",)


@admin.register(Expense)
class ExpenseAdmin(admin.ModelAdmin):
    list_display = ("user", "category", "amount", "date", "description")
    list_filter = ("category",)
    search_fields = ("description", "user__email")
    date_hierarchy = "date"
