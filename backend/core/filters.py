from rest_framework.filters import OrderingFilter


class AliasingOrderingFilter(OrderingFilter):
    """
    DRF's OrderingFilter lets `ordering_fields` pair a field with a display
    *label*, but the client still has to send the real field/lookup path —
    there's no built-in way to expose a friendlier public name. This adds
    that: a view sets `ordering_field_aliases = {"category": "category__name"}`
    so `?ordering=category` is both a valid, allow-listed value *and* gets
    translated to the actual queryset lookup before `order_by()` runs.
    """

    def get_ordering(self, request, queryset, view):
        ordering = super().get_ordering(request, queryset, view)
        aliases = getattr(view, "ordering_field_aliases", {})
        if not ordering or not aliases:
            return ordering

        translated = []
        for term in ordering:
            descending = term.startswith("-")
            field = term[1:] if descending else term
            field = aliases.get(field, field)
            translated.append(f"-{field}" if descending else field)
        return translated
