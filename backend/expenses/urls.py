from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import CategoryViewSet, DashboardView, ExpenseViewSet

router = DefaultRouter(trailing_slash=False)
router.register("expenses", ExpenseViewSet, basename="expense")
router.register("categories", CategoryViewSet, basename="category")

urlpatterns = [
    path("dashboard", DashboardView.as_view(), name="dashboard"),
    path("", include(router.urls)),
]
