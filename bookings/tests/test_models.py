import datetime
from decimal import Decimal
from django.core.exceptions import ValidationError
from django.db import IntegrityError
from tests.base import BaseTestCase
from bookings.models import (
    Booking,
    Passenger,
    SeatAssignment,
    BookingAudit,
    BookingStatus,
    PaymentStatus,
    PassengerType,
    GenderChoices,
)
from flights.models import Flight, FareClass, FareRule


class BookingModelTests(BaseTestCase):
    """
    Unit tests for Booking, Passenger, SeatAssignment, and BookingAudit models.
    """

    def setUp(self):
        self.user = self.create_user(email="bookingmodel@example.com")
        self.stack = self.create_flight_stack(
            origin_code="DEL",
            destination_code="BOM",
            airline_code="AI",
            flight_number="AI101",
            price=Decimal("4500.00"),
        )
        self.booking, self.passengers = self.create_booking(
            user=self.user,
            flight_stack=self.stack,
            passenger_count=1,
        )

    def test_pnr_auto_generated(self):
        """B-M-01: PNR is automatically generated upon booking save."""
        self.assertIsNotNone(self.booking.pnr)
        self.assertEqual(len(self.booking.pnr), 6)
        self.assertTrue(self.booking.pnr.isalnum())
        self.assertTrue(self.booking.pnr.isupper() or any(c.isdigit() for c in self.booking.pnr))

    def test_booking_str(self):
        """B-M-05: Booking.__str__ returns 'PNR - flight_number'."""
        expected = f"{self.booking.pnr} - {self.stack['flight'].flight_number}"
        self.assertEqual(str(self.booking), expected)

    def test_passenger_str(self):
        """B-M-06: Passenger.__str__ returns 'First Last - PNR'."""
        p = self.passengers[0]
        expected = f"{p.first_name} {p.last_name} - {self.booking.pnr}"
        self.assertEqual(str(p), expected)

    def test_booking_clean_fare_rule_mismatch(self):
        """B-M-03: booking.clean() raises ValidationError when fare_rule.flight != booking.flight."""
        other_stack = self.create_flight_stack(
            origin_code="CCU",
            destination_code="MAA",
            airline_code="6E",
            flight_number="6E505",
            price=Decimal("3500.00"),
        )
        self.booking.fare_rule = other_stack["fare_rule"]
        with self.assertRaises(ValidationError):
            self.booking.clean()

    def test_booking_clean_zero_passengers(self):
        """B-M-04: total_passengers <= 0 raises ValidationError in clean()."""
        self.booking.total_passengers = 0
        with self.assertRaises(ValidationError):
            self.booking.clean()

    def test_seat_assignment_str_and_unique_together(self):
        """B-M-07: SeatAssignment string representation and unique flight/seat_number constraint."""
        sa = SeatAssignment.objects.create(
            booking=self.booking,
            passenger=self.passengers[0],
            flight=self.stack["flight"],
            seat_number="12A",
            is_confirmed=True,
        )
        self.assertEqual(str(sa), f"{self.stack['flight'].flight_number} - 12A")

        # Duplicate seat on same flight must raise IntegrityError
        other_user = self.create_user(email="otherseat@example.com")
        other_booking, other_passengers = self.create_booking(
            user=other_user,
            flight_stack=self.stack,
            passenger_count=1,
        )
        with self.assertRaises(IntegrityError):
            SeatAssignment.objects.create(
                booking=other_booking,
                passenger=other_passengers[0],
                flight=self.stack["flight"],
                seat_number="12A",
            )

    def test_booking_audit_str(self):
        """B-M-08: BookingAudit.__str__ returns 'PNR - action'."""
        audit = BookingAudit.objects.create(
            booking=self.booking,
            actor=self.user,
            action="BOOKING_CREATED",
            note="Test note",
        )
        self.assertEqual(str(audit), f"{self.booking.pnr} - BOOKING_CREATED")

    def test_booking_soft_delete(self):
        """B-M-09: Soft-delete booking sets is_deleted=True."""
        booking_id = self.booking.id
        self.booking.delete()

        self.assertTrue(Booking.objects.filter(id=booking_id, is_deleted=True).exists())
