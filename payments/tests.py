from decimal import Decimal
from unittest.mock import patch
from django.utils import timezone
from datetime import timedelta
from rest_framework import status

from tests.base import BaseTestCase
from bookings.models import Booking, BookingStatus, PaymentStatus, BookingAudit
from payments.models import Payment, PaymentProvider
from payments.services import PaymentService


class PaymentModelAndServiceTests(BaseTestCase):
    def setUp(self):
        self.user = self.create_user(email="payer@example.com")
        self.stack = self.create_flight_stack(
            origin_code="DEL",
            destination_code="BOM",
            price=Decimal("5000.00"),
            seats=10,
        )
        self.booking, _ = self.create_booking(
            user=self.user,
            flight_stack=self.stack,
            passenger_count=1,
            status=BookingStatus.HELD,
            payment_status=PaymentStatus.PENDING,
        )
        self.booking.expires_at = timezone.now() + timedelta(minutes=15)
        self.booking.save()

    def test_payment_model_creation(self):
        """P-M-01: Payment model creation with default pending status."""
        payment = Payment.objects.create(
            booking=self.booking,
            user=self.user,
            provider=PaymentProvider.MOCK,
            amount=self.booking.total_amount,
            currency="INR",
            order_id="order_test_123",
        )
        self.assertEqual(payment.status, PaymentStatus.PENDING)
        self.assertEqual(payment.amount, Decimal("5000.00"))
        self.assertIn("Payment", str(payment))

    def test_payment_service_create_order(self):
        """P-S-01: PaymentService.create_payment_order creates order for HELD booking."""
        payment = PaymentService.create_payment_order(
            booking=self.booking,
            provider="mock",
            user=self.user,
        )
        self.assertIsNotNone(payment.id)
        self.assertEqual(payment.status, PaymentStatus.PENDING)
        self.assertTrue(payment.order_id.startswith("order_mock_"))
        self.assertTrue(
            BookingAudit.objects.filter(booking=self.booking, action="payment_initiated").exists()
        )

    def test_payment_service_create_order_expired_booking_fails(self):
        """P-S-02: PaymentService rejects order creation for expired bookings."""
        from django.core.exceptions import ValidationError
        self.booking.expires_at = timezone.now() - timedelta(minutes=1)
        self.booking.save()

        with self.assertRaises(ValidationError):
            PaymentService.create_payment_order(booking=self.booking)

    @patch("bookings.tasks.send_booking_confirmed_email.delay")
    @patch("bookings.tasks.generate_ticket_artifact.delay")
    @patch("flights.tasks.refresh_flight_cache.delay")
    def test_payment_service_verify_and_capture(self, mock_cache, mock_ticket, mock_email):
        """P-S-03: PaymentService.verify_and_capture_payment confirms booking and triggers tasks."""
        payment = PaymentService.create_payment_order(booking=self.booking, user=self.user)
        captured = PaymentService.verify_and_capture_payment(
            order_id=payment.order_id,
            transaction_id="txn_test_999",
            payment_method="upi",
        )
        self.assertEqual(captured.status, PaymentStatus.SUCCESS)
        self.assertEqual(captured.transaction_id, "txn_test_999")

        self.booking.refresh_from_db()
        self.assertEqual(self.booking.booking_status, BookingStatus.CONFIRMED)
        self.assertEqual(self.booking.payment_status, PaymentStatus.SUCCESS)
        self.assertIsNotNone(self.booking.confirmed_at)

        self.assertTrue(
            BookingAudit.objects.filter(booking=self.booking, action="payment_success").exists()
        )
        self.assertTrue(
            BookingAudit.objects.filter(booking=self.booking, action="booking_confirmed").exists()
        )

    def test_payment_service_record_failure(self):
        """P-S-04: PaymentService.record_payment_failure marks payment as FAILED."""
        payment = PaymentService.create_payment_order(booking=self.booking, user=self.user)
        failed = PaymentService.record_payment_failure(
            order_id=payment.order_id,
            error_message="Card declined by issuing bank",
        )
        self.assertEqual(failed.status, PaymentStatus.FAILED)
        self.assertEqual(failed.error_message, "Card declined by issuing bank")
        self.booking.refresh_from_db()
        self.assertEqual(self.booking.payment_status, PaymentStatus.FAILED)

    def test_payment_service_process_refund_refundable(self):
        """P-S-05: Refund processed when fare rule is refundable."""
        self.booking.fare_rule.refundable = True
        self.booking.fare_rule.save()

        payment = PaymentService.create_payment_order(booking=self.booking, user=self.user)
        PaymentService.verify_and_capture_payment(order_id=payment.order_id)

        refunded = PaymentService.process_refund(booking=self.booking, reason="Flight cancelled by user")
        self.assertIsNotNone(refunded)
        self.assertEqual(refunded.status, PaymentStatus.REFUNDED)
        self.assertEqual(refunded.refunded_amount, Decimal("5000.00"))

        self.booking.refresh_from_db()
        self.assertEqual(self.booking.payment_status, PaymentStatus.REFUNDED)


class PaymentAPITests(BaseTestCase):
    def setUp(self):
        self.user = self.create_user(email="api_payer@example.com")
        self.other_user = self.create_user(email="other_payer@example.com")
        self.stack = self.create_flight_stack(
            origin_code="DEL",
            destination_code="BOM",
            price=Decimal("3500.00"),
            seats=10,
        )
        self.booking, _ = self.create_booking(
            user=self.user,
            flight_stack=self.stack,
            passenger_count=1,
            status=BookingStatus.HELD,
            payment_status=PaymentStatus.PENDING,
        )
        self.booking.expires_at = timezone.now() + timedelta(minutes=15)
        self.booking.save()
        self.client.force_authenticate(user=self.user)

    def test_api_create_payment_order(self):
        """P-A-01: POST /api/v1/payments/create-order/ creates order."""
        payload = {
            "booking_id": str(self.booking.id),
            "provider": "mock",
        }
        res = self.client.post("/api/v1/payments/create-order/", payload, format="json")
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertIn("order_id", res.data)
        self.assertEqual(res.data["status"], "pending")
        self.assertEqual(res.data["amount"], "3500.00")

    def test_api_create_payment_order_other_user_forbidden(self):
        """P-A-02: Non-staff cannot create payment order for another user's booking."""
        self.client.force_authenticate(user=self.other_user)
        payload = {
            "booking_id": str(self.booking.id),
            "provider": "mock",
        }
        res = self.client.post("/api/v1/payments/create-order/", payload, format="json")
        self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN)

    @patch("bookings.tasks.send_booking_confirmed_email.delay")
    @patch("bookings.tasks.generate_ticket_artifact.delay")
    @patch("flights.tasks.refresh_flight_cache.delay")
    def test_api_verify_payment_success(self, mock_cache, mock_ticket, mock_email):
        """P-A-03: POST /api/v1/payments/verify/ confirms payment & booking."""
        payment = PaymentService.create_payment_order(booking=self.booking, user=self.user)
        payload = {
            "order_id": payment.order_id,
            "transaction_id": "txn_mock_success_1",
            "payment_method": "card",
        }
        res = self.client.post("/api/v1/payments/verify/", payload, format="json")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data["status"], "success")

        self.booking.refresh_from_db()
        self.assertEqual(self.booking.booking_status, BookingStatus.CONFIRMED)

    @patch("bookings.tasks.send_booking_confirmed_email.delay")
    @patch("bookings.tasks.generate_ticket_artifact.delay")
    @patch("flights.tasks.refresh_flight_cache.delay")
    def test_api_webhook_payment_captured(self, mock_cache, mock_ticket, mock_email):
        """P-A-04: POST /api/v1/payments/webhook/ handles payment.captured."""
        self.client.force_authenticate(user=None)
        payment = PaymentService.create_payment_order(booking=self.booking, user=self.user)
        payload = {
            "event": "payment.captured",
            "order_id": payment.order_id,
            "transaction_id": "txn_webhook_123",
        }
        res = self.client.post("/api/v1/payments/webhook/", payload, format="json")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data["status"], "processed")

        payment.refresh_from_db()
        self.assertEqual(payment.status, PaymentStatus.SUCCESS)

    def test_api_cancel_booking_triggers_refund_on_paid_booking(self):
        """P-A-05: Cancelling a paid refundable booking triggers payment refund."""
        self.booking.fare_rule.refundable = True
        self.booking.fare_rule.save()

        # Mark paid
        payment = PaymentService.create_payment_order(booking=self.booking, user=self.user)
        PaymentService.verify_and_capture_payment(order_id=payment.order_id)

        # Cancel
        res = self.client.post(f"/api/v1/bookings/{self.booking.id}/cancel/", {"reason": "Change of plan"}, format="json")
        self.assertEqual(res.status_code, status.HTTP_200_OK)

        self.booking.refresh_from_db()
        self.assertEqual(self.booking.booking_status, BookingStatus.CANCELLED)
        self.assertEqual(self.booking.payment_status, PaymentStatus.REFUNDED)

        payment.refresh_from_db()
        self.assertEqual(payment.status, PaymentStatus.REFUNDED)
        self.assertEqual(payment.refunded_amount, Decimal("3500.00"))
