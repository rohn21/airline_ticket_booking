import os
import time
from decimal import Decimal
from unittest.mock import patch
from django.urls import reverse
from django.test.utils import CaptureQueriesContext
from django.db import connection
from rest_framework import status
from tests.base import BaseTestCase
from bookings.models import Booking, BookingStatus, PaymentStatus
from tickets.services import PDFService


class OptimizationBenchmarkTests(BaseTestCase):
    """
    Test suite to measure BEFORE vs AFTER performance metrics for:
    1. Ticket download PDF generation calls & latency
    2. Booking confirm/cancel DB query counts
    """

    def setUp(self):
        self.user = self.create_user(email="benchmark_user@example.com")
        self.stack = self.create_flight_stack(
            origin_code="DEL",
            destination_code="BOM",
            airline_code="AI",
            flight_number="AI999",
            price=Decimal("4500.00"),
        )
        self.booking, _ = self.create_booking(
            user=self.user,
            flight_stack=self.stack,
            status=BookingStatus.HELD,
            payment_status=PaymentStatus.PENDING,
        )
        self.client.force_authenticate(user=self.user)

    def test_benchmark_ticket_download_calls_and_latency(self):
        """Measures ReportLab PDF calls and latency on ticket download."""
        self.booking.booking_status = BookingStatus.CONFIRMED
        self.booking.payment_status = PaymentStatus.SUCCESS
        self.booking.save()

        url = reverse("ticket-download", kwargs={"pnr": self.booking.pnr})

        with patch.object(PDFService, "generate_ticket_pdf", wraps=PDFService.generate_ticket_pdf) as mock_pdf:
            # First download request
            t0 = time.perf_counter()
            res1 = self.client.get(url)
            dur1 = (time.perf_counter() - t0) * 1000.0
            calls1 = mock_pdf.call_count

            # Second download request
            t1 = time.perf_counter()
            res2 = self.client.get(url)
            dur2 = (time.perf_counter() - t1) * 1000.0
            calls2 = mock_pdf.call_count - calls1

        print(f"\n[BENCHMARK TICKET DOWNLOAD] First Download: {dur1:.2f}ms (PDF calls: {calls1})")
        print(f"[BENCHMARK TICKET DOWNLOAD] Second Download: {dur2:.2f}ms (PDF calls: {calls2})")

        self.assertEqual(res1.status_code, status.HTTP_200_OK)
        self.assertEqual(res2.status_code, status.HTTP_200_OK)

    @patch("bookings.tasks.send_booking_confirmed_email.delay")
    @patch("bookings.tasks.generate_ticket_artifact.delay")
    @patch("flights.tasks.refresh_flight_cache.delay")
    def test_benchmark_booking_confirm_queries(self, mock_c, mock_t, mock_e):
        """Measures query count during booking confirmation."""
        confirm_url = f"/api/v1/bookings/{self.booking.id}/confirm/"
        with CaptureQueriesContext(connection) as ctx:
            t0 = time.perf_counter()
            res = self.client.post(confirm_url, {"note": "Test"}, format="json")
            dur = (time.perf_counter() - t0) * 1000.0

        query_count = len(ctx.captured_queries)
        print(f"\n[BENCHMARK BOOKING CONFIRM] Latency: {dur:.2f}ms | Queries: {query_count}")
        self.assertEqual(res.status_code, status.HTTP_200_OK)

    @patch("flights.tasks.refresh_flight_cache.delay")
    def test_benchmark_booking_cancel_queries(self, mock_refresh):
        """Measures query count during booking cancellation."""
        cancel_url = f"/api/v1/bookings/{self.booking.id}/cancel/"
        with CaptureQueriesContext(connection) as ctx:
            t0 = time.perf_counter()
            res = self.client.post(cancel_url, {"reason": "Change of plans"}, format="json")
            dur = (time.perf_counter() - t0) * 1000.0

        query_count = len(ctx.captured_queries)
        print(f"\n[BENCHMARK BOOKING CANCEL] Latency: {dur:.2f}ms | Queries: {query_count}")
        self.assertEqual(res.status_code, status.HTTP_200_OK)

    def test_benchmark_flight_list_cache_and_filter_bypass(self):
        """Measures DB queries and latency for cold cache vs warm cache vs filtered list."""
        from django.core.cache import cache
        cache.clear()

        list_url = "/api/v1/flights/"
        # Request 1: Cold cache (hits DB, caches result)
        with CaptureQueriesContext(connection) as ctx_cold:
            t0 = time.perf_counter()
            res_cold = self.client.get(list_url)
            dur_cold = (time.perf_counter() - t0) * 1000.0

        queries_cold = len(ctx_cold.captured_queries)

        # Request 2: Warm cache (reads from cache, 0 DB queries!)
        with CaptureQueriesContext(connection) as ctx_warm:
            t1 = time.perf_counter()
            res_warm = self.client.get(list_url)
            dur_warm = (time.perf_counter() - t1) * 1000.0

        queries_warm = len(ctx_warm.captured_queries)

        # Request 3: Filtered query (bypasses cache to guarantee correct filtered results)
        origin_id = str(self.stack["origin"].id)
        filtered_url = f"/api/v1/flights/?origin={origin_id}"
        with CaptureQueriesContext(connection) as ctx_filter:
            t2 = time.perf_counter()
            res_filter = self.client.get(filtered_url)
            dur_filter = (time.perf_counter() - t2) * 1000.0

        queries_filter = len(ctx_filter.captured_queries)

        print(f"\n[BENCHMARK FLIGHT LIST] Cold Cache: {dur_cold:.2f}ms | Queries: {queries_cold}")
        print(f"[BENCHMARK FLIGHT LIST] Warm Cache: {dur_warm:.2f}ms | Queries: {queries_warm} (0 DB HIT)")
        print(f"[BENCHMARK FLIGHT LIST] Filtered Query: {dur_filter:.2f}ms | Queries: {queries_filter}")

        self.assertEqual(res_cold.status_code, status.HTTP_200_OK)
        self.assertEqual(res_warm.status_code, status.HTTP_200_OK)
        self.assertEqual(res_filter.status_code, status.HTTP_200_OK)
        self.assertEqual(queries_warm, 0, "Warm cache list must issue 0 database queries.")
        self.assertEqual(len(res_filter.data["results"]), 1)

    def test_benchmark_notifications_atomic_mark_all_read(self):
        """Measures latency and query count for bulk atomic mark all notifications as read."""
        from notifications.models import Notification, NotificationStatus
        Notification.objects.bulk_create([
            Notification(user=self.user, subject=f"Notice {i}", body=f"Body {i}", status=NotificationStatus.PENDING)
            for i in range(10)
        ])

        read_all_url = "/api/v1/notifications/read-all/"
        with CaptureQueriesContext(connection) as ctx:
            t0 = time.perf_counter()
            res = self.client.post(read_all_url)
            dur = (time.perf_counter() - t0) * 1000.0

        query_count = len(ctx.captured_queries)
        print(f"\n[BENCHMARK NOTIFICATIONS MARK ALL READ] Latency: {dur:.2f}ms | Queries: {query_count}")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(Notification.objects.filter(user=self.user, status=NotificationStatus.READ).count(), 10)
