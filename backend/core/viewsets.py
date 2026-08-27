from rest_framework import viewsets

from .views import EnvelopeMixin


class UserScopedModelViewSet(EnvelopeMixin, viewsets.ModelViewSet):
    """
    Base for any resource that belongs to a single user.

    Scoping the queryset to `request.user` here — rather than trusting a
    client-supplied user id, and rather than an IsOwner permission check —
    means DRF's own `get_object()` naturally 404s (not 403s) on another
    user's row: it's simply absent from the queryset, so its existence is
    never revealed to a user who doesn't own it. Every subclass gets this
    for free.
    """

    def get_queryset(self):
        return super().get_queryset().filter(user=self.request.user)

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)
