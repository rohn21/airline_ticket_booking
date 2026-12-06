from decimal import Decimal
import datetime
from django.utils import timezone
from tests.base import BaseTestCase
from flights.models import Airport, Airline, Aircraft, Route, Flight, FareClass, FareRule
from flights.serializers import (
    AirportSerializer,
    FlightReadSerializer,
    FlightWriteSerializer,
    FareRuleReadSerializer,
)


class FlightSerializerTests(BaseTestCase):
    """
    Tests for Flight serializers (Read/Write serializers, nested representations, validations).
    """

    def setUp(self):
        self.stack = self.create_flight_stack(
            origin_code="HYD",
            destination_code="BLR",
            airline_code="UK",
            flight_number="UK808",
            price=Decimal("4200.00"),
        )
        self.flight = self.stack["flight"]

    def test_airport_serializer_validation(self):
        """F-SR-01: AirportSerializer validation on code."""
        data = {
            "name": "Rajiv Gandhi International Airport",
            "code": "HYD",  # Duplicate code
            "city": "Hyderabad",
            "country": "India",
        }
        serializer = AirportSerializer(data=data)
        self.assertFalse(serializer.is_valid())
        self.assertIn("code", serializer.errors)

    def test_flight_read_serializer_nested(self):
        """F-SR-03: FlightReadSerializer contains nested airline, route, and fare_rules."""
        serializer = FlightReadSerializer(instance=self.flight)
        data = serializer.data

        self.assertEqual(data["flight_number"], "UK808")
        self.assertIsInstance(data["airline"], dict)
        self.assertEqual(data["airline"]["code"], "UK")
        self.assertIsInstance(data["route"], dict)
        self.assertEqual(data["route"]["origin"]["code"], "HYD")
        self.assertEqual(data["route"]["destination"]["code"], "BLR")
        self.assertIsInstance(data["fare_rules"], list)
        self.assertEqual(len(data["fare_rules"]), 1)

    def test_flight_write_serializer_valid(self):
        """F-SR-04: FlightWriteSerializer validates foreign key IDs properly."""
        dep = timezone.now() + datetime.timedelta(days=5)
        arr = dep + datetime.timedelta(hours=2)

        data = {
            "flight_number": "UK909",
            "airline_id": str(self.stack["airline"].id),
            "route_id": str(self.stack["route"].id),
            "aircraft_id": str(self.stack["aircraft"].id),
            "departure_time": dep.isoformat(),
            "arrival_time": arr.isoformat(),
            "total_seats": 150,
            "seats_available": 150,
            "status": "scheduled",
        }
        serializer = FlightWriteSerializer(data=data)
        self.assertTrue(serializer.is_valid(), serializer.errors)
        flight = serializer.save()
        self.assertEqual(flight.flight_number, "UK909")

    def test_fare_rule_read_serializer(self):
        """Verify FareRuleReadSerializer stringRelatedField fare_class and price string formatting."""
        fare_rule = self.stack["fare_rule"]
        serializer = FareRuleReadSerializer(instance=fare_rule)
        data = serializer.data

        self.assertEqual(data["price"], "4200.00")
        self.assertIn("fare_class", data)
        self.assertIn("Economy", data["fare_class"])
