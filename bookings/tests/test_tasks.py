from decimal import Decimal
from unittest.mock import patch
from tests.base import BaseTestCase
from bookings.models import Booking, BookingAudit, BookingStatus
from notifications.models import NotificationTemplate, NotificationChannel
from bookings.tasks import (
    send_booking_created_email,
    send_booking_confirmed_email,
    generate_ticket_artifact,
    create_booking_audit_log,
)


class BookingTaskTests(BaseTestCase):
    """
    Unit tests for booking asynchronous Celery tasks.
    """

    def setUp(self):
        self.user = self.create_user(email="bookingtask@example.com")
        self.stack = self.create_flight_stack(
            origin_code="DEL",
            destination_code="BOM",
            airline_code="AI",
            flight_number="AI101",
            price=Decimal("4500.00"),
        )
        self.booking, _ = self.create_booking(user=self.user, flight_stack=self.stack)

        # Seed templates needed by email tasks
        NotificationTemplate.objects.get_or_create(
            code="BOOKING_CREATED",
            channel=NotificationChannel.EMAIL,
            defaults={
                "subject": "Booking {pnr} Created",
                "body_text": "Your booking {pnr} is created.",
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

    @patch("notifications.services.notification_service.NotificationService.send")
    def test_send_booking_created_email(self, mock_notif_send):
        """B-T-01: send_booking_created_email triggers NotificationService.send."""
        res = send_booking_created_email(str(self.booking.id))
        self.assertEqual(res["status"], "created_email_queued")
        mock_notif_send.assert_called_once()
        kwargs = mock_notif_send.call_args[1]
        self.assertEqual(kwargs["event_code"], "BOOKING_CREATED")
        self.assertEqual(kwargs["recipient_email"], self.booking.contact_email)

    @patch("notifications.services.notification_service.NotificationService.send")
    def test_send_booking_confirmed_email(self, mock_notif_send):
        """B-T-02: send_booking_confirmed_email triggers NotificationService.send."""
        res = send_booking_confirmed_email(str(self.booking.id))
        self.assertEqual(res["status"], "confirmed_email_queued")
        mock_notif_send.assert_called_once()
        kwargs = mock_notif_send.call_args[1]
        self.assertEqual(kwargs["event_code"], "BOOKING_CONFIRMED")

    @patch("tickets.services.ticket_service.TicketService.generate_and_save", return_value="/media/tickets/ticket.pdf")
    def test_generate_ticket_artifact(self, mock_ticket_gen):
        """B-T-03: generate_ticket_artifact task calls TicketService."""
        res = generate_ticket_artifact(str(self.booking.id))
        self.assertEqual(res["status"], "ticket_generation_done")
        self.assertEqual(res["ticket_url"], "/media/tickets/ticket.pdf")
        mock_ticket_gen.assert_called_once_with(str(self.booking.id))

    def test_create_booking_audit_log(self):
        """B-T-04: create_booking_audit_log creates a BookingAudit row."""
        res = create_booking_audit_log(
            booking_id=str(self.booking.id),
            action="booking_confirmed",
            note="Test note",
            metadata={"status": "confirmed"},
            actor_id=str(self.user.id),
        )
        self.assertEqual(res["action"], "booking_confirmed")
        self.assertTrue(
            BookingAudit.objects.filter(
                booking=self.booking,
                action="booking_confirmed",
            ).exists()
        )
