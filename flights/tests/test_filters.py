from decimal import Decimal
import datetime
from django.utils import timezone
from tests.base import BaseTestCase
from flights.models import Flight
from flights.views import FlightFilter


class FlightFilterTests(BaseTestCase):
    """
    Tests for FlightFilter (origin, destination, airline, flight_type, departure_date).
    """

    def setUp(self):
        self.stack1 = self.create_flight_stack(
            origin_code="DEL",
            destination_code="BOM",
            airline_code="AI",
            flight_number="AI101",
            price=Decimal("5000.00"),
        )
        self.stack2 = self.create_flight_stack(
            origin_code="BLR",
            destination_code="GOI",
            airline_code="6E",
            flight_number="6E303",
            price=Decimal("3000.00"),
        )
        self.flight1 = self.stack1["flight"]
        self.flight2 = self.stack2["flight"]

    def test_filter_by_origin_uuid(self):
        """F-FL-01: Filter flights by origin airport UUID."""
        origin_id = self.stack1["origin"].id
        f = FlightFilter({"origin": str(origin_id)}, queryset=Flight.objects.all())
        qs = f.qs
        self.assertEqual(qs.count(), 1)
        self.assertEqual(qs.first().flight_number, "AI101")

    def test_filter_by_destination_uuid(self):
        """F-FL-02: Filter flights by destination airport UUID."""
        dest_id = self.stack2["destination"].id
        f = FlightFilter({"destination": str(dest_id)}, queryset=Flight.objects.all())
        qs = f.qs
        self.assertEqual(qs.count(), 1)
        self.assertEqual(qs.first().flight_number, "6E303")

    def test_filter_by_airline_uuid(self):
        """F-FL-03: Filter flights by airline UUID."""
        airline_id = self.stack1["airline"].id
        f = FlightFilter({"airline": str(airline_id)}, queryset=Flight.objects.all())
        qs = f.qs
        self.assertEqual(qs.count(), 1)
        self.assertEqual(qs.first().flight_number, "AI101")

    def test_filter_by_flight_type(self):
        """F-FL-04: Filter flights by domestic/international flight_type."""
        f = FlightFilter({"flight_type": "domestic"}, queryset=Flight.objects.all())
        qs = f.qs
        self.assertEqual(qs.count(), 2)

    def test_filter_by_departure_date(self):
        """F-FL-05: Filter flights by departure date."""
        dep_date = self.flight1.departure_time.date()
        f = FlightFilter({"departure_date": dep_date.isoformat()}, queryset=Flight.objects.all())
        qs = f.qs
        self.assertGreaterEqual(qs.count(), 1)
