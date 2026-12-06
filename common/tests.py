import logging
from unittest.mock import Mock, patch
from django.core.exceptions import ValidationError as DjangoValidationError
from django.http import Http404, HttpResponse
from django.test import RequestFactory, TestCase
from rest_framework import status
from rest_framework.exceptions import ValidationError as DRFValidationError, NotAuthenticated, PermissionDenied, NotFound
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import User
from common.middleware.logging_middleware import RequestLoggingMiddleware
from common.exceptions.handler import custom_exception_handler
from common.pagination import StandardResultsSetPagination, FastCursorPagination
from common.decorators.timing import log_execution_time
from flights.models import Airport


class CommonUtilitiesTests(TestCase):
    """
    Automated test suite for Phase 7 Common Utilities Layer:
    - RequestLoggingMiddleware
    - custom_exception_handler
    - StandardResultsSetPagination & FastCursorPagination
    - log_execution_time decorator
    """

    def setUp(self):
        self.factory = RequestFactory()

    # --- 1. Middleware Tests ---

    def test_logging_middleware_generates_request_id_and_timing_headers(self):
        request = self.factory.get("/api/v1/flights/")
        middleware = RequestLoggingMiddleware(lambda req: HttpResponse("OK", status=200))

        response = middleware(request)

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.has_header("X-Request-ID"))
        self.assertTrue(response.has_header("X-Response-Time"))
        self.assertTrue(response["X-Response-Time"].endswith("ms"))
        self.assertEqual(request.request_id, response["X-Request-ID"])

    def test_logging_middleware_propagates_existing_request_id(self):
        custom_id = "trace-client-abc-123"
        request = self.factory.get("/api/v1/flights/", HTTP_X_REQUEST_ID=custom_id)
        middleware = RequestLoggingMiddleware(lambda req: HttpResponse("OK", status=200))

        response = middleware(request)

        self.assertEqual(response["X-Request-ID"], custom_id)
        self.assertEqual(request.request_id, custom_id)

    def test_logging_middleware_logs_authenticated_user(self):
        user = User.objects.create_user(email="middleware_user@example.com", password="Password123!")
        request = self.factory.get("/api/v1/bookings/")
        request.user = user

        middleware = RequestLoggingMiddleware(lambda req: HttpResponse("OK", status=200))

        with self.assertLogs("common.middleware.request_logger", level="INFO") as log_cm:
            middleware(request)

        log_output = "\n".join(log_cm.output)
        self.assertIn("middleware_user@example.com", log_output)
        self.assertIn("/api/v1/bookings/", log_output)

    # --- 2. Exception Handler Tests ---

    def test_exception_handler_drf_validation_error(self):
        exc = DRFValidationError(detail={"email": ["This field is required."]})
        context = {"view": APIView()}

        res = custom_exception_handler(exc, context)

        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("error", res.data)
        self.assertEqual(res.data["error"]["status_code"], 400)
        self.assertEqual(res.data["error"]["code"], "ValidationError")
        # Legacy/backwards compatibility check
        self.assertIn("email", res.data)
        self.assertEqual(res.data["email"], ["This field is required."])

    def test_exception_handler_auth_and_permission_errors(self):
        # 401 NotAuthenticated
        exc_auth = NotAuthenticated()
        res_auth = custom_exception_handler(exc_auth, {"view": APIView()})
        self.assertEqual(res_auth.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertIn("error", res_auth.data)
        self.assertEqual(res_auth.data["error"]["status_code"], 401)

        # 403 PermissionDenied
        exc_perm = PermissionDenied()
        res_perm = custom_exception_handler(exc_perm, {"view": APIView()})
        self.assertEqual(res_perm.status_code, status.HTTP_403_FORBIDDEN)
        self.assertIn("error", res_perm.data)
        self.assertEqual(res_perm.data["error"]["status_code"], 403)

    def test_exception_handler_django_validation_and_404(self):
        # Django ValidationError -> 400
        exc_django = DjangoValidationError("Invalid postal code format.")
        res_val = custom_exception_handler(exc_django, {"view": APIView()})
        self.assertEqual(res_val.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(res_val.data["error"]["status_code"], 400)

        # Django Http404 -> 404
        exc_404 = Http404("Airport with specified code does not exist.")
        res_404 = custom_exception_handler(exc_404, {"view": APIView()})
        self.assertEqual(res_404.status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(res_404.data["error"]["status_code"], 404)

    def test_exception_handler_unhandled_server_error(self):
        exc_unknown = ZeroDivisionError("division by zero in pricing engine")
        res_500 = custom_exception_handler(exc_unknown, {"view": APIView()})

        self.assertEqual(res_500.status_code, status.HTTP_500_INTERNAL_SERVER_ERROR)
        self.assertIn("error", res_500.data)
        self.assertEqual(res_500.data["error"]["status_code"], 500)
        self.assertEqual(res_500.data["error"]["code"], "InternalServerError")

    # --- 3. Pagination Tests ---

    def test_standard_results_set_pagination(self):
        for i in range(15):
            Airport.objects.create(
                code=f"T{i:02d}",
                name=f"Test Airport {i}",
                city=f"City {i}",
                country="India",
            )

        paginator = StandardResultsSetPagination()
        qs = Airport.objects.filter(code__startswith="T").order_by("code")

        django_request = self.factory.get("/api/v1/airports/?page=1&page_size=5")
        drf_request = Request(django_request)

        page = paginator.paginate_queryset(qs, drf_request)
        response = paginator.get_paginated_response(page)

        self.assertEqual(response.data["count"], 15)
        self.assertEqual(response.data["total_pages"], 3)
        self.assertEqual(response.data["current_page"], 1)
        self.assertEqual(response.data["page_size"], 5)
        self.assertEqual(len(response.data["results"]), 5)
        self.assertIsNotNone(response.data["next"])
        self.assertIsNone(response.data["previous"])

    def test_fast_cursor_pagination(self):
        for i in range(5):
            Airport.objects.create(
                code=f"C{i:02d}",
                name=f"Cursor Airport {i}",
                city=f"City {i}",
                country="India",
            )

        paginator = FastCursorPagination()
        qs = Airport.objects.filter(code__startswith="C").order_by("-created_at")

        django_request = self.factory.get("/api/v1/airports/")
        drf_request = Request(django_request)

        page = paginator.paginate_queryset(qs, drf_request)
        response = paginator.get_paginated_response(page)

        self.assertIn("results", response.data)
        self.assertIn("next", response.data)
        self.assertIn("previous", response.data)
        self.assertEqual(len(response.data["results"]), 5)

    # --- 4. Decorator Tests ---

    def test_log_execution_time_decorator(self):
        custom_logger = logging.getLogger("test_timing_logger")

        @log_execution_time(logger_instance=custom_logger, log_level=logging.INFO)
        def sample_heavy_calculation(x, y):
            return x * y + 42

        with self.assertLogs("test_timing_logger", level="INFO") as log_cm:
            result = sample_heavy_calculation(10, 5)

        self.assertEqual(result, 92)
        log_output = "\n".join(log_cm.output)
        self.assertIn("Executed", log_output)
        self.assertIn("sample_heavy_calculation", log_output)
        self.assertIn("ms", log_output)
