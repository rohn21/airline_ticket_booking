import datetime
import io
import os
import tempfile
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.utils import timezone
from rest_framework.test import APITestCase

from tests.base import BaseTestCase
from flights.models import Airport, Airline, Aircraft, Route, Flight, FareClass, FareRule
from bookings.models import Booking, BookingStatus, PaymentStatus, BookingAudit
from operations.reports import export_bookings_csv, export_revenue_csv, export_occupancy_csv

User = get_user_model()


class OperationsManagementCommandTests(BaseTestCase):
    """
    Automated test suite for Phase 5 operational commands and reports:
    - seed_users
    - seed_flights
    - import_routes
    - expire_stale_bookings
    - generate_report / exporters
    """

    def test_seed_users_command(self):
        """Test seed_users creates all standard roles with verified email and profiles."""
        out = io.StringIO()
        call_command("seed_users", clean=True, stdout=out)
        output = out.getvalue()

        self.assertIn("Successfully seeded users", output)
        self.assertTrue(User.objects.filter(email="admin@airline.com", is_staff=True, is_superuser=True).exists())
        self.assertTrue(User.objects.filter(email="ops@airline.com", is_staff=True, is_superuser=False).exists())
        self.assertTrue(User.objects.filter(email="agent@airline.com", is_staff=True, is_superuser=False).exists())
        self.assertTrue(User.objects.filter(email="john.doe@example.com", is_staff=False).exists())

        admin = User.objects.get(email="admin@airline.com")
        self.assertTrue(admin.check_password("Password123!"))
        self.assertTrue(admin.is_email_verified)
        self.assertEqual(admin.profile.first_name, "Chief")

    def test_seed_flights_command(self):
        """Test seed_flights generates airports, airlines, aircraft, routes, flights, and fare rules."""
        out = io.StringIO()
        call_command("seed_flights", days=3, clear=True, stdout=out)
        output = out.getvalue()

        self.assertIn("Flight inventory seeding complete", output)
        self.assertTrue(Airport.objects.filter(code="DEL").exists())
        self.assertTrue(Airport.objects.filter(code="BOM").exists())
        self.assertTrue(Airline.objects.filter(code="AI").exists())
        self.assertTrue(Aircraft.objects.filter(registration="VT-EXA").exists())
        self.assertTrue(Route.objects.filter(origin__code="DEL", destination__code="BOM").exists())

        # Verify flights and fare rules exist
        flights = Flight.objects.filter(flight_number="AI101")
        self.assertTrue(flights.exists())
        fl = flights.first()
        self.assertEqual(fl.fare_rules.count(), 2)  # Economy + Business
        self.assertTrue(fl.fare_rules.filter(fare_class__code="Y").exists())
        self.assertTrue(fl.fare_rules.filter(fare_class__code="J").exists())

    def test_import_routes_command_builtin_and_dry_run(self):
        """Test import_routes command with dry-run and commit mode using default catalog."""
        # 1. Dry run
        out_dry = io.StringIO()
        call_command("import_routes", dry_run=True, stdout=out_dry)
        self.assertIn("Dry run validated", out_dry.getvalue())

        # 2. Execution mode
        out_exec = io.StringIO()
        call_command("import_routes", stdout=out_exec)
        self.assertIn("Route import finished", out_exec.getvalue())
        self.assertTrue(Route.objects.filter(origin__code="DEL", destination__code="BOM").exists())

    def test_import_routes_from_custom_csv_file(self):
        """Test import_routes command parsing a custom CSV route definition file."""
        csv_content = (
            "origin_code,destination_code,flight_type,distance_km,duration_minutes,code\n"
            "PNQ,GOI,domestic,420.00,65,PNQ-GOI\n"
        )
        with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False) as f:
            f.write(csv_content)
            temp_path = f.name

        try:
            out = io.StringIO()
            call_command("import_routes", file=temp_path, stdout=out)
            self.assertIn("Route import finished", out.getvalue())
            self.assertTrue(Route.objects.filter(origin__code="PNQ", destination__code="GOI").exists())
        finally:
            if os.path.exists(temp_path):
                os.unlink(temp_path)

    @patch("flights.tasks.refresh_flight_cache.delay")
    def test_expire_stale_bookings_command(self, mock_cache):
        """Test expire_stale_bookings command atomically marks expired holds and releases seats."""
        stack = self.create_flight_stack(seats=10)
        flight = stack["flight"]

        # 1. Active held booking (should NOT expire)
        active_booking, _ = self.create_booking(
            flight_stack=stack,
            status=BookingStatus.HELD,
            user=self.create_user(email="active_hold@example.com"),
        )
        active_booking.expires_at = timezone.now() + datetime.timedelta(minutes=10)
        active_booking.save(update_fields=["expires_at"])

        # 2. Stale held booking (SHOULD expire)
        stale_booking, _ = self.create_booking(
            flight_stack=stack,
            status=BookingStatus.HELD,
            user=self.create_user(email="stale_hold@example.com"),
        )
        stale_booking.expires_at = timezone.now() - datetime.timedelta(minutes=5)
        stale_booking.save(update_fields=["expires_at"])

        # Allocate seats for stale booking
        flight.seats_available = 8
        flight.save(update_fields=["seats_available"])

        # Dry run test
        out_dry = io.StringIO()
        call_command("expire_stale_bookings", dry_run=True, stdout=out_dry)
        self.assertIn("[WOULD EXPIRE]", out_dry.getvalue())
        stale_booking.refresh_from_db()
        self.assertEqual(stale_booking.booking_status, BookingStatus.HELD)

        # Execution mode
        out_exec = io.StringIO()
        call_command("expire_stale_bookings", stdout=out_exec)
        self.assertIn("Successfully expired 1 stale bookings", out_exec.getvalue())

        stale_booking.refresh_from_db()
        self.assertEqual(stale_booking.booking_status, BookingStatus.EXPIRED)

        flight.refresh_from_db()
        self.assertEqual(flight.seats_available, 9)  # 8 + 1 released

        # Verify audit log
        audit = BookingAudit.objects.filter(booking=stale_booking, action="booking_expired").first()
        self.assertIsNotNone(audit)

        # Active booking remained intact
        active_booking.refresh_from_db()
        self.assertEqual(active_booking.booking_status, BookingStatus.HELD)

    def test_generate_report_command_and_exporters(self):
        """Test report exporters and generate_report command for bookings, revenue, and occupancy."""
        stack = self.create_flight_stack(price=Decimal("5000.00"), seats=50)
        booking, _ = self.create_booking(
            flight_stack=stack,
            status=BookingStatus.CONFIRMED,
            payment_status=PaymentStatus.SUCCESS,
            user=self.create_user(email="report_tester@example.com"),
        )

        # 1. Test Bookings report
        out_b = io.StringIO()
        call_command("generate_report", type="bookings", stdout=out_b)
        res_b = out_b.getvalue()
        self.assertIn("PNR,Flight Number", res_b)
        self.assertIn(booking.pnr, res_b)

        # 2. Test Revenue report
        out_r = io.StringIO()
        call_command("generate_report", type="revenue", stdout=out_r)
        res_r = out_r.getvalue()
        self.assertIn("Total Revenue", res_r)
        self.assertIn(stack["flight"].flight_number, res_r)

        # 3. Test Occupancy report
        out_o = io.StringIO()
        call_command("generate_report", type="occupancy", stdout=out_o)
        res_o = out_o.getvalue()
        self.assertIn("Load Factor (%)", res_o)
        self.assertIn(stack["flight"].flight_number, res_o)

        # 4. Test file export
        with tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False) as tf:
            temp_report = tf.name

        try:
            call_command("generate_report", type="bookings", output=temp_report)
            self.assertTrue(os.path.exists(temp_report))
            with open(temp_report, "r") as f:
                content = f.read()
                self.assertIn(booking.pnr, content)
        finally:
            if os.path.exists(temp_report):
                os.unlink(temp_report)
