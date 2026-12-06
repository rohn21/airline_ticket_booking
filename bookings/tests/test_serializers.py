import datetime
from decimal import Decimal
from unittest.mock import patch
from tests.base import BaseTestCase
from bookings.models import Booking, Passenger, BookingStatus, PaymentStatus, PassengerType
from bookings.serializers import (
    BookingCreateSerializer,
    BookingContactUpdateSerializer,
    BookingCancelSerializer,
    BookingConfirmSerializer,
    PassengerWriteSerializer,
)


class BookingSerializerTests(BaseTestCase):
    """
    Unit tests for booking serializers (Create, ContactUpdate, Cancel, Confirm, PassengerWrite).
    """

    def setUp(self):
        self.user = self.create_user(email="bookingser@example.com")
        self.stack = self.create_flight_stack(
            origin_code="DEL",
            destination_code="BOM",
            airline_code="AI",
            flight_number="AI101",
            price=Decimal("4500.00"),
            seats=10,
        )
        self.flight = self.stack["flight"]
        self.fare_rule = self.stack["fare_rule"]

    @patch("bookings.tasks.create_booking_audit_log.delay")
    def test_booking_create_valid(self, mock_audit):
        """B-SR-01: BookingCreateSerializer creates booking with passengers."""
        payload = {
            "flight_id": str(self.flight.id),
            "fare_rule_id": str(self.fare_rule.id),
            "contact_email": "passenger@example.com",
            "contact_phone": "+919876543210",
            "remarks": "Window seat preferred",
            "passengers": [
                {
                    "passenger_type": "adult",
                    "gender": "male",
                    "first_name": "Rohan",
                    "last_name": "Sharma",
                    "date_of_birth": "1992-05-15",
                    "seat_number": "3A",
                }
            ],
        }
        serializer = BookingCreateSerializer(data=payload)
        self.assertTrue(serializer.is_valid(), serializer.errors)
        booking = serializer.save()

        self.assertIsNotNone(booking.pnr)
        self.assertEqual(booking.booking_status, BookingStatus.HELD)
        self.assertEqual(booking.total_passengers, 1)
        self.assertEqual(booking.total_amount, Decimal("4500.00"))
        self.assertEqual(booking.passengers.count(), 1)

    def test_booking_create_no_passengers(self):
        """B-SR-02: Empty passengers list raises validation error."""
        payload = {
            "flight_id": str(self.flight.id),
            "fare_rule_id": str(self.fare_rule.id),
            "contact_email": "passenger@example.com",
            "contact_phone": "+919876543210",
            "passengers": [],
        }
        serializer = BookingCreateSerializer(data=payload)
        self.assertFalse(serializer.is_valid())
        self.assertIn("passengers", serializer.errors)

    def test_booking_create_fare_rule_mismatch(self):
        """B-SR-03: fare_rule not belonging to flight raises validation error."""
        other_stack = self.create_flight_stack(
            origin_code="CCU",
            destination_code="GAU",
            airline_code="6E",
            flight_number="6E888",
            price=Decimal("3000.00"),
        )
        payload = {
            "flight_id": str(self.flight.id),
            "fare_rule_id": str(other_stack["fare_rule"].id),
            "contact_email": "passenger@example.com",
            "contact_phone": "+919876543210",
            "passengers": [
                {
                    "passenger_type": "adult",
                    "first_name": "Test",
                    "last_name": "User",
                    "date_of_birth": "1990-01-01",
                }
            ],
        }
        serializer = BookingCreateSerializer(data=payload)
        self.assertFalse(serializer.is_valid())
        self.assertIn("fare_rule_id", serializer.errors)

    def test_booking_create_insufficient_seats(self):
        """B-SR-04: seats_available < passenger_count raises validation error."""
        self.flight.seats_available = 1
        self.flight.save()

        payload = {
            "flight_id": str(self.flight.id),
            "fare_rule_id": str(self.fare_rule.id),
            "contact_email": "test@example.com",
            "contact_phone": "+919876543210",
            "passengers": [
                {"passenger_type": "adult", "first_name": "P1", "last_name": "U", "date_of_birth": "1990-01-01"},
                {"passenger_type": "adult", "first_name": "P2", "last_name": "U", "date_of_birth": "1990-01-01"},
            ],
        }
        serializer = BookingCreateSerializer(data=payload)
        self.assertFalse(serializer.is_valid())
        self.assertIn("flight_id", serializer.errors)

    def test_booking_create_duplicate_seat_numbers(self):
        """B-SR-06: Duplicate seat numbers in same booking raises error."""
        payload = {
            "flight_id": str(self.flight.id),
            "fare_rule_id": str(self.fare_rule.id),
            "contact_email": "test@example.com",
            "contact_phone": "+919876543210",
            "passengers": [
                {"passenger_type": "adult", "first_name": "P1", "last_name": "U", "date_of_birth": "1990-01-01", "seat_number": "4A"},
                {"passenger_type": "adult", "first_name": "P2", "last_name": "U", "date_of_birth": "1990-01-01", "seat_number": "4A"},
            ],
        }
        serializer = BookingCreateSerializer(data=payload)
        self.assertFalse(serializer.is_valid())
        self.assertIn("passengers", serializer.errors)

    def test_passenger_write_dob_required_for_adult(self):
        """B-SR-07: Adult passenger without DOB raises error."""
        data = {
            "passenger_type": "adult",
            "first_name": "NoDOB",
            "last_name": "User",
        }
        serializer = PassengerWriteSerializer(data=data)
        self.assertFalse(serializer.is_valid())
        self.assertIn("date_of_birth", serializer.errors)

    def test_passenger_write_short_passport(self):
        """B-SR-08: Passport number < 5 chars raises error."""
        data = {
            "passenger_type": "adult",
            "first_name": "ShortPass",
            "last_name": "User",
            "date_of_birth": "1990-01-01",
            "passport_number": "A12",
        }
        serializer = PassengerWriteSerializer(data=data)
        self.assertFalse(serializer.is_valid())
        self.assertIn("passport_number", serializer.errors)

    def test_contact_update_blocked_on_cancelled_and_ticketed(self):
        """B-SR-09 / B-SR-10: Cannot update contact on CANCELLED or TICKETED bookings."""
        booking, _ = self.create_booking(
            user=self.user,
            flight_stack=self.stack,
            status=BookingStatus.CANCELLED,
        )
        serializer = BookingContactUpdateSerializer(
            instance=booking,
            data={"contact_email": "new@example.com"},
            partial=True,
        )
        self.assertFalse(serializer.is_valid())

        booking.booking_status = BookingStatus.TICKETED
        booking.save()
        serializer = BookingContactUpdateSerializer(
            instance=booking,
            data={"contact_email": "new@example.com"},
            partial=True,
        )
        self.assertFalse(serializer.is_valid())

    def test_cancel_already_cancelled_or_ticketed(self):
        """B-SR-11 / B-SR-12: Cancelling already cancelled or ticketed booking raises error."""
        booking, _ = self.create_booking(
            user=self.user,
            flight_stack=self.stack,
            status=BookingStatus.CANCELLED,
        )
        serializer = BookingCancelSerializer(instance=booking, data={"reason": "Test"})
        self.assertFalse(serializer.is_valid())

        booking.booking_status = BookingStatus.TICKETED
        booking.save()
        serializer = BookingCancelSerializer(instance=booking, data={"reason": "Test"})
        self.assertFalse(serializer.is_valid())

    @patch("bookings.tasks.create_booking_audit_log.delay")
    def test_cancel_sets_cancelled_at(self, mock_audit):
        """B-SR-16: BookingCancelSerializer sets booking_status=CANCELLED and cancelled_at."""
        booking, _ = self.create_booking(
            user=self.user,
            flight_stack=self.stack,
            status=BookingStatus.HELD,
        )
        serializer = BookingCancelSerializer(instance=booking, data={"reason": "Trip change"})
        self.assertTrue(serializer.is_valid(), serializer.errors)
        cancelled = serializer.save()

        self.assertEqual(cancelled.booking_status, BookingStatus.CANCELLED)
        self.assertIsNotNone(cancelled.cancelled_at)

    def test_confirm_cancelled_or_already_confirmed(self):
        """B-SR-13 / B-SR-14: Confirming cancelled or confirmed booking raises error."""
        booking, _ = self.create_booking(
            user=self.user,
            flight_stack=self.stack,
            status=BookingStatus.CANCELLED,
        )
        serializer = BookingConfirmSerializer(instance=booking, data={"note": "Paid"})
        self.assertFalse(serializer.is_valid())

        booking.booking_status = BookingStatus.CONFIRMED
        booking.save()
        serializer = BookingConfirmSerializer(instance=booking, data={"note": "Paid"})
        self.assertFalse(serializer.is_valid())

    @patch("bookings.tasks.create_booking_audit_log.delay")
    def test_confirm_sets_payment_success(self, mock_audit):
        """B-SR-15: BookingConfirmSerializer sets CONFIRMED, SUCCESS, and confirmed_at."""
        booking, _ = self.create_booking(
            user=self.user,
            flight_stack=self.stack,
            status=BookingStatus.HELD,
            payment_status=PaymentStatus.PENDING,
        )
        serializer = BookingConfirmSerializer(instance=booking, data={"note": "Payment received"})
        self.assertTrue(serializer.is_valid(), serializer.errors)
        confirmed = serializer.save()

        self.assertEqual(confirmed.booking_status, BookingStatus.CONFIRMED)
        self.assertEqual(confirmed.payment_status, PaymentStatus.SUCCESS)
        self.assertIsNotNone(confirmed.confirmed_at)

    @patch("bookings.tasks.create_booking_audit_log.delay")
    def test_booking_create_allocates_flight_seats(self, mock_audit):
        """B-SR-17: BookingCreateSerializer atomically allocates flight seats."""
        initial_seats = self.flight.seats_available
        payload = {
            "flight_id": str(self.flight.id),
            "fare_rule_id": str(self.fare_rule.id),
            "contact_email": "passenger@example.com",
            "contact_phone": "+919876543210",
            "passengers": [
                {
                    "passenger_type": "adult",
                    "gender": "female",
                    "first_name": "Sara",
                    "last_name": "Khan",
                    "date_of_birth": "1994-08-20",
                }
            ],
        }
        serializer = BookingCreateSerializer(data=payload)
        self.assertTrue(serializer.is_valid(), serializer.errors)
        booking = serializer.save()

        self.flight.refresh_from_db()
        self.assertEqual(self.flight.seats_available, initial_seats - 1)
        self.assertIsNotNone(booking.expires_at)

    @patch("bookings.tasks.create_booking_audit_log.delay")
    def test_booking_cancel_releases_flight_seats(self, mock_audit):
        """B-SR-18: BookingCancelSerializer atomically releases flight seats."""
        # First book a seat
        payload = {
            "flight_id": str(self.flight.id),
            "fare_rule_id": str(self.fare_rule.id),
            "contact_email": "passenger@example.com",
            "contact_phone": "+919876543210",
            "passengers": [
                {
                    "passenger_type": "adult",
                    "gender": "male",
                    "first_name": "Ali",
                    "last_name": "Raza",
                    "date_of_birth": "1991-03-12",
                }
            ],
        }
        create_serializer = BookingCreateSerializer(data=payload)
        self.assertTrue(create_serializer.is_valid())
        booking = create_serializer.save()

        self.flight.refresh_from_db()
        seats_after_booking = self.flight.seats_available

        cancel_serializer = BookingCancelSerializer(instance=booking, data={"reason": "Customer request"})
        self.assertTrue(cancel_serializer.is_valid())
        cancel_serializer.save()

        self.flight.refresh_from_db()
        self.assertEqual(self.flight.seats_available, seats_after_booking + 1)

