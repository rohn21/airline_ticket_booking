from decimal import Decimal
from django.db import IntegrityError
from tests.base import BaseTestCase
from flights.models import Airport, Airline, Aircraft, Route, Flight, FareClass, FareRule


class FlightModelTests(BaseTestCase):
    """
    Unit tests for Flight models: Airport, Airline, Aircraft, Route, Flight,
    FareClass, FareRule, seat allocation, and constraint validations.
    """

    def setUp(self):
        self.stack = self.create_flight_stack(
            origin_code="BOM",
            destination_code="DEL",
            airline_code="6E",
            flight_number="6E202",
            price=Decimal("5000.00"),
            seats=180,
        )
        self.flight = self.stack["flight"]

    def test_airport_str(self):
        """F-M-01: Airport.__str__ returns 'CODE - City, Country'."""
        origin = self.stack["origin"]
        self.assertEqual(str(origin), f"{origin.code} - {origin.city}, {origin.country}")

    def test_airline_str(self):
        """Verify Airline.__str__ returns 'Name (Code)'."""
        airline = self.stack["airline"]
        self.assertEqual(str(airline), f"{airline.name} ({airline.code})")

    def test_aircraft_str(self):
        """Verify Aircraft.__str__ returns 'Model (Registration)'."""
        aircraft = self.stack["aircraft"]
        self.assertEqual(str(aircraft), f"{aircraft.model} ({aircraft.registration})")

    def test_route_str_and_unique_together(self):
        """F-M-02: Route string representation and duplicate prevention."""
        route = self.stack["route"]
        self.assertEqual(
            str(route),
            f"{route.origin.code} → {route.destination.code} ({route.flight_type})",
        )

        # Duplicate route with same origin, destination, and flight_type should raise IntegrityError
        with self.assertRaises(IntegrityError):
            Route.objects.create(
                origin=route.origin,
                destination=route.destination,
                flight_type=route.flight_type,
            )

    def test_flight_str(self):
        """F-M-03: Flight.__str__ returns 'AIRLINE_CODE FLIGHT_NUMBER (ROUTE)'."""
        expected = f"{self.flight.airline.code} {self.flight.flight_number} ({self.flight.route})"
        self.assertEqual(str(self.flight), expected)

    def test_flight_allocate_seats_success(self):
        """F-M-04: allocate_seats(num) decrements seats_available and returns True."""
        initial_seats = self.flight.seats_available
        success = self.flight.allocate_seats(3)
        self.assertTrue(success)

        self.flight.refresh_from_db()
        self.assertEqual(self.flight.seats_available, initial_seats - 3)

    def test_flight_allocate_seats_no_availability(self):
        """F-M-05: allocate_seats returns False when requested seats exceed availability."""
        self.flight.seats_available = 1
        self.flight.save()

        success = self.flight.allocate_seats(2)
        self.assertFalse(success)

        self.flight.refresh_from_db()
        self.assertEqual(self.flight.seats_available, 1)

    def test_flight_release_seats(self):
        """F-M-06: release_seats(num) increments seats_available without exceeding total_seats."""
        self.flight.seats_available = 170
        self.flight.total_seats = 180
        self.flight.save()

        self.flight.release_seats(5)
        self.flight.refresh_from_db()
        self.assertEqual(self.flight.seats_available, 175)

        # Attempt to release beyond total_seats should cap at total_seats
        self.flight.release_seats(100)
        self.flight.refresh_from_db()
        self.assertEqual(self.flight.seats_available, 180)

    def test_fare_rule_unique_together(self):
        """F-M-07: Duplicate (flight, fare_class) raises IntegrityError."""
        with self.assertRaises(IntegrityError):
            FareRule.objects.create(
                flight=self.flight,
                fare_class=self.stack["fare_class"],
                price=Decimal("6000.00"),
            )
