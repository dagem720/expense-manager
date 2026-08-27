from rest_framework.pagination import LimitOffsetPagination
from rest_framework.response import Response


class DefaultPagination(LimitOffsetPagination):
    """Caps page size so a client can never force an unbounded SELECT."""

    default_limit = 20
    max_limit = 100

    def get_paginated_response(self, data):
        return Response(
            {
                "results": data,
                "count": self.count,
                "limit": self.limit,
                "offset": self.offset,
            }
        )
