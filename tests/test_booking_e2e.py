import time
from decimal import Decimal
from unittest.mock import patch
from django.urls import reverse
from rest_framework import status
from tests.base import BaseTestCase
from bookings.models import Booking, BookingStatus, PaymentStatus
from notifications.models import Notification, NotificationTemplate, NotificationChannel


class BookingEndToEndTests(BaseTestCase):
    """
    End-to-end integration tests testing the complete user journey:
    registration/login -> flight inventory -> booking creation -> confirmation -> ticket PDF & QR.
    Includes full-journey latency and query baselines.
    """

    def setUp(self):
        self.email = "e2e_traveler@example.com"
        self.password = "TravelerPass123!"
        self.user = self.create_user(email=self.email, password=self.password)
        self.client.force_authenticate(user=self.user)

        # Seed notification templates
        NotificationTemplate.objects.get_or_create(
            code="BOOKING_CREATED",
            channel=NotificationChannel.EMAIL,
            defaults={
                "subject": "Booking {pnr} Created",
                "body_text": "Your booking {pnr} for flight {flight_number} is created.",
            },
        )
        NotificationTemplate.objects.get_or_create(
            code="BOOKING_CONFIRMED",
            channel=NotificationChannel.EMAIL,
            defaults={
                "subject": "Booking {pnr} Confirmed",
                "body_text": "Your booking {pnr} is confirmed.",
            },
        )

        self.stack = self.create_flight_stack(
            origin_code="DEL",
            destination_code="BOM",
            airline_code="AI",
            flight_number="AI888",
            price=Decimal("4000.00"),
            seats=180,
        )
        self.flight = self.stack["flight"]
        self.fare_rule = self.stack["fare_rule"]

    @patch("notifications.services.email_service.EmailService.send_email", return_value=True)
    def test_full_booking_lifecycle_happy_path(self, mock_email):
        """
        E-01: Full happy path:
        1. User creates booking (held)
        2. User confirms booking (confirmed / payment success)
        3. User downloads ticket PDF
        4. User fetches ticket QR code
        """
        # Step 1: Create booking
        booking_payload = {
            "flight_id": str(self.flight.id),
            "fare_rule_id": str(self.fare_rule.id),
            "contact_email": self.email,
            "contact_phone": "+919988776655",
            "passengers": [
                {
                    "passenger_type": "adult",
                    "gender": "male",
                    "first_name": "Raj",
                    "last_name": "Kumar",
                    "date_of_birth": "1988-04-12",
                    "seat_number": "10A",
                }
            ],
        }
        res_create = self.client.post("/api/v1/bookings/", booking_payload, format="json")
        self.assertEqual(res_create.status_code, status.HTTP_201_CREATED)
        booking_id = res_create.data["id"]
        pnr = res_create.data["pnr"]
        self.assertEqual(res_create.data["booking_status"], "held")

        # Step 2: Confirm booking
        res_confirm = self.client.post(f"/api/v1/bookings/{booking_id}/confirm/", {"note": "Credit Card"}, format="json")
        self.assertEqual(res_confirm.status_code, status.HTTP_200_OK)
        self.assertEqual(res_confirm.data["booking_status"], "confirmed")
        self.assertEqual(res_confirm.data["payment_status"], "success")

        # Step 3: Download ticket PDF
        download_url = reverse("ticket-download", kwargs={"pnr": pnr})
        res_pdf = self.client.get(download_url)
        self.assertEqual(res_pdf.status_code, status.HTTP_200_OK)
        self.assertEqual(res_pdf["Content-Type"], "application/pdf")
        self.assertTrue(res_pdf.content.startswith(b"%PDF"))

        # Step 4: Fetch QR code
        qr_url = reverse("ticket-qr", kwargs={"pnr": pnr})
        res_qr = self.client.get(qr_url)
        self.assertEqual(res_qr.status_code, status.HTTP_200_OK)
        self.assertEqual(res_qr["Content-Type"], "image/png")

    def test_booking_cancelled_cannot_confirm(self):
        """E-02: Cancelled booking cannot be confirmed subsequently."""
        booking, _ = self.create_booking(user=self.user, flight_stack=self.stack, status=BookingStatus.HELD)

        # Cancel booking
        res_cancel = self.client.post(f"/api/v1/bookings/{booking.id}/cancel/", {"reason": "Cancelled"}, format="json")
        self.assertEqual(res_cancel.status_code, status.HTTP_200_OK)

        # Attempt confirm -> should return 400
        res_confirm = self.client.post(f"/api/v1/bookings/{booking.id}/confirm/", {}, format="json")
        self.assertEqual(res_confirm.status_code, status.HTTP_400_BAD_REQUEST)

    def test_booking_with_multiple_passengers(self):
        """E-03: Booking with 3 passengers calculates total amount and creates all passenger records."""
        payload = {
            "flight_id": str(self.flight.id),
            "fare_rule_id": str(self.fare_rule.id),
            "contact_email": self.email,
            "contact_phone": "+919876543210",
            "passengers": [
                {"passenger_type": "adult", "gender": "male", "first_name": "P1", "last_name": "L", "date_of_birth": "1980-01-01", "seat_number": "1A"},
                {"passenger_type": "adult", "gender": "female", "first_name": "P2", "last_name": "L", "date_of_birth": "1985-02-02", "seat_number": "1B"},
                {"passenger_type": "child", "gender": "male", "first_name": "P3", "last_name": "L", "date_of_birth": "2015-03-03", "seat_number": "1C"},
            ],
        }
        res = self.client.post("/api/v1/bookings/", payload, format="json")
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(res.data["total_passengers"], 3)
        self.assertEqual(res.data["total_amount"], "12000.00")  # 3 * 4000.00
        self.assertEqual(len(res.data["passengers"]), 3)

    def test_double_booking_different_passengers(self):
        """E-04: Two separate bookings on same flight both succeed."""
        b1, _ = self.create_booking(user=self.user, flight_stack=self.stack)
        b2, _ = self.create_booking(user=self.user, flight_stack=self.stack)
        self.assertNotEqual(b1.pnr, b2.pnr)
        self.assertEqual(Booking.objects.filter(flight=self.flight).count(), 2)

    @patch("notifications.services.email_service.EmailService.send_email", return_value=True)
    def test_notification_created_on_booking_confirmation(self, mock_email):
        """E-05: Confirming booking creates a Notification record for the user via captureOnCommitCallbacks."""
        booking, _ = self.create_booking(user=self.user, flight_stack=self.stack, status=BookingStatus.HELD, payment_status=PaymentStatus.PENDING)

        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(f"/api/v1/bookings/{booking.id}/confirm/", {}, format="json")

        notifications = Notification.objects.filter(user=self.user)
        self.assertGreaterEqual(notifications.count(), 1)

    @patch("notifications.services.email_service.EmailService.send_email", return_value=True)
    def test_full_lifecycle_latency_budget(self, mock_email):
        """
        E-06 (Perf): Complete lifecycle wall-clock latency measurement:
        (Create booking -> Confirm booking -> Download PDF) under 2000ms.
        """
        def run_full_flow():
            payload = {
                "flight_id": str(self.flight.id),
                "fare_rule_id": str(self.fare_rule.id),
                "contact_email": self.email,
                "contact_phone": "+919988776655",
                "passengers": [
                    {
                        "passenger_type": "adult",
                        "first_name": "Perf",
                        "last_name": "Traveler",
                        "date_of_birth": "1990-01-01",
                        "seat_number": "12F",
                    }
                ],
            }
            c_res = self.client.post("/api/v1/bookings/", payload, format="json")
            b_id = c_res.data["id"]
            pnr = c_res.data["pnr"]

            self.client.post(f"/api/v1/bookings/{b_id}/confirm/", {}, format="json")
            self.client.get(reverse("ticket-download", kwargs={"pnr": pnr}))

        self.assert_latency_under(2000.0, run_full_flow)
