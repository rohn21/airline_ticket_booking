from rest_framework.pagination import PageNumberPagination, CursorPagination
from rest_framework.response import Response


class StandardResultsSetPagination(PageNumberPagination):
    """
    Standard pagination for API collection endpoints with client-configurable page size,
    total pages, and current page metadata.
    """
    page_size = 10
    page_size_query_param = "page_size"
    max_page_size = 100

    def get_paginated_response(self, data):
        return Response({
            "count": self.page.paginator.count,
            "total_pages": self.page.paginator.num_pages,
            "current_page": self.page.number,
            "page_size": self.get_page_size(self.request),
            "next": self.get_next_link(),
            "previous": self.get_previous_link(),
            "results": data,
        })


class FastCursorPagination(CursorPagination):
    """
    High-performance cursor-based pagination for high-volume append-only streams
    (e.g., audit trails, event feeds, real-time activity).
    Prevents offset performance degradation on millions of rows.
    """
    page_size = 20
    cursor_query_param = "cursor"
    ordering = "-created_at"
