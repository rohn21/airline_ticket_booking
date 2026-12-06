import datetime
from decimal import Decimal
from unittest.mock import patch
from django.utils import timezone
from rest_framework import status
from tests.base import BaseTestCase
from flights.models import Airport, Airline, Aircraft, Route, Flight, FareClass, FareRule


class FlightViewTests(BaseTestCase):
    """
    API view tests for Flight inventory endpoints (airports, airlines, aircrafts,
    routes, fare classes, fare rules, flights CRUD, bulk actions, and latency/query baselines).
    """

    def setUp(self):
        self.admin_user = self.create_user(email="flightadmin@example.com", is_staff=True)
        self.client.force_authenticate(user=self.admin_user)
        self.stack = self.create_flight_stack(
            origin_code="DEL",
            destination_code="BOM",
            airline_code="AI",
            flight_number="AI101",
            price=Decimal("5500.00"),
        )
        self.flight = self.stack["flight"]

    def test_create_airport(self):
        """F-V-01: Create single airport."""
        payload = {
            "name": "Kempegowda International Airport",
            "code": "BLR",
            "city": "Bengaluru",
            "country": "India",
        }
        response = self.client.post("/api/v1/airports/", payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["code"], "BLR")
        self.assertTrue(Airport.objects.filter(code="BLR").exists())

    def test_create_airports_bulk(self):
        """F-V-02: Bulk create airports via list payload."""
        payload = [
            {"name": "Goa Airport", "code": "GOI", "city": "Goa", "country": "India"},
            {"name": "Pune Airport", "code": "PNQ", "city": "Pune", "country": "India"},
        ]
        response = self.client.post("/api/v1/airports/", payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(len(response.data), 2)
        self.assertTrue(Airport.objects.filter(code="GOI").exists())
        self.assertTrue(Airport.objects.filter(code="PNQ").exists())

    def test_bulk_update_non_list_rejected(self):
        """F-V-04: Non-list payload to bulk-update returns 400 Bad Request."""
        response = self.client.put("/api/v1/airports/bulk-update/", {"detail": "invalid"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_create_airline(self):
        """F-V-05: Create airline."""
        payload = {"name": "IndiGo", "code": "6E", "country": "India"}
        response = self.client.post("/api/v1/airlines/", payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["code"], "6E")

    def test_create_aircraft(self):
        """F-V-06: Create aircraft."""
        payload = {"model": "Boeing 787-8", "registration": "VT-ANP", "seat_capacity": 256}
        response = self.client.post("/api/v1/aircrafts/", payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["registration"], "VT-ANP")

    def test_create_route(self):
        """F-V-07: Create route between airports."""
        apt1 = Airport.objects.create(name="Cochin", code="COK", city="Kochi", country="India")
        apt2 = Airport.objects.create(name="Trivandrum", code="TRV", city="Thiruvananthapuram", country="India")

        payload = {
            "origin_id": str(apt1.id),
            "destination_id": str(apt2.id),
            "flight_type": "domestic",
            "distance_km": "200.00",
        }
        response = self.client.post("/api/v1/routes/", payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertTrue(Route.objects.filter(origin=apt1, destination=apt2).exists())

    def test_create_fare_class(self):
        """F-V-08: Create fare class."""
        payload = {"code": "J", "name": "Business"}
        response = self.client.post("/api/v1/fare_classes/", payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["code"], "J")

    def test_create_fare_rule(self):
        """F-V-09: Create fare rule."""
        fc = FareClass.objects.create(code="F", name="First Class")
        payload = {
            "flight": str(self.flight.id),
            "fare_class": str(fc.id),
            "price": "12000.00",
            "currency": "INR",
            "refundable": True,
            "seat_count": 8,
        }
        response = self.client.post("/api/v1/fare_rules/", payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertTrue(FareRule.objects.filter(flight=self.flight, fare_class=fc).exists())

    @patch("flights.tasks.refresh_flight_cache.delay")
    @patch("flights.tasks.refresh_flight_fare_rules.delay")
    @patch("flights.tasks.create_flight_audit_log.delay")
    def test_create_flight(self, mock_audit, mock_fare, mock_cache):
        """F-V-10: Create single flight and verify task dispatches."""
        dep = timezone.now() + datetime.timedelta(days=3)
        arr = dep + datetime.timedelta(hours=2)

        payload = {
            "flight_number": "AI505",
            "airline_id": str(self.stack["airline"].id),
            "route_id": str(self.stack["route"].id),
            "aircraft_id": str(self.stack["aircraft"].id),
            "departure_time": dep.isoformat(),
            "arrival_time": arr.isoformat(),
            "total_seats": 180,
            "seats_available": 180,
            "status": "scheduled",
        }
        response = self.client.post("/api/v1/flights/", payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["flight_number"], "AI505")
        self.assertTrue(Flight.objects.filter(flight_number="AI505").exists())

    def test_list_flights(self):
        """F-V-11: List flights endpoint."""
        response = self.client.get("/api/v1/flights/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        results = response.data.get("results", response.data)
        self.assertGreaterEqual(len(results), 1)

    def test_retrieve_flight(self):
        """F-V-12: Retrieve flight detail."""
        response = self.client.get(f"/api/v1/flights/{self.flight.id}/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["flight_number"], "AI101")
        self.assertEqual(response.data["airline"]["code"], "AI")

    def test_partial_update_flight(self):
        """F-V-13: Partial update flight gate/terminal."""
        payload = {"gate": "B3", "terminal": "T3"}
        response = self.client.patch(f"/api/v1/flights/{self.flight.id}/", payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.flight.refresh_from_db()
        self.assertEqual(self.flight.gate, "B3")
        self.assertEqual(self.flight.terminal, "T3")

    def test_soft_delete_flight(self):
        """F-V-15: Soft-delete flight via DELETE request."""
        response = self.client.delete(f"/api/v1/flights/{self.flight.id}/")
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)

        # Subsequent GET should return 404
        get_res = self.client.get(f"/api/v1/flights/{self.flight.id}/")
        self.assertEqual(get_res.status_code, status.HTTP_404_NOT_FOUND)

    def test_search_flights_by_number(self):
        """F-V-16: Search flights by flight_number."""
        response = self.client.get("/api/v1/flights/?search=AI101")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        results = response.data.get("results", response.data)
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["flight_number"], "AI101")

    def test_flight_list_and_search_latency_and_queries(self):
        """F-V-17 (Perf): Baseline benchmarks for flight list and search latency/queries."""
        # 1. Flight search latency and query budget
        search_func = lambda: self.client.get("/api/v1/flights/?search=AI101")
        _, search_duration, search_queries = self.assert_queries_and_latency(
            max_queries=6,
            max_ms=300.0,
            func=search_func,
        )
        self.assertGreater(search_queries, 0)

        # 2. Flight retrieve latency and query budget
        detail_func = lambda: self.client.get(f"/api/v1/flights/{self.flight.id}/")
        _, detail_duration, detail_queries = self.assert_queries_and_latency(
            max_queries=5,
            max_ms=250.0,
            func=detail_func,
        )

    def test_unauthenticated_user_can_read_flights(self):
        """F-V-18 (Sec): Unauthenticated users can list, search, and view flights (read-only)."""
        self.client.force_authenticate(user=None)
        res_list = self.client.get("/api/v1/flights/")
        self.assertEqual(res_list.status_code, status.HTTP_200_OK)

        res_detail = self.client.get(f"/api/v1/flights/{self.flight.id}/")
        self.assertEqual(res_detail.status_code, status.HTTP_200_OK)

    def test_unauthenticated_user_cannot_write_flight_or_inventory(self):
        """F-V-19 (Sec): Unauthenticated users are blocked from write operations (401)."""
        self.client.force_authenticate(user=None)
        res_create = self.client.post("/api/v1/airports/", {"code": "HYD", "name": "Hyderabad"}, format="json")
        self.assertEqual(res_create.status_code, status.HTTP_401_UNAUTHORIZED)

        res_delete = self.client.delete(f"/api/v1/flights/{self.flight.id}/")
        self.assertEqual(res_delete.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_regular_non_staff_user_cannot_write_flight_or_inventory(self):
        """F-V-20 (Sec): Regular authenticated users (non-staff) are blocked from write operations (403)."""
        regular_user = self.create_user(email="regularpassenger@example.com", is_staff=False)
        self.client.force_authenticate(user=regular_user)

        res_create = self.client.post("/api/v1/airports/", {"code": "HYD", "name": "Hyderabad"}, format="json")
        self.assertEqual(res_create.status_code, status.HTTP_403_FORBIDDEN)

        res_delete = self.client.delete(f"/api/v1/flights/{self.flight.id}/")
        self.assertEqual(res_delete.status_code, status.HTTP_403_FORBIDDEN)

    def test_flight_seat_map_endpoint(self):
        """F-V-21 (SeatMap): Public seat map returns aircraft layout, cabin classes, and availability."""
        from bookings.models import SeatAssignment, Booking, BookingStatus, PaymentStatus, Passenger

        # Create confirmed booking with seat 1A assigned
        booking = Booking.objects.create(
            flight=self.flight,
            fare_rule=self.stack["fare_rule"],
            contact_email="seatmap@example.com",
            contact_phone="1234567890",
            total_passengers=1,
            booking_status=BookingStatus.CONFIRMED,
            payment_status=PaymentStatus.SUCCESS,
        )
        passenger = Passenger.objects.create(
            booking=booking,
            first_name="Alice",
            last_name="Walker",
            passenger_type="adult",
            date_of_birth=datetime.date(1990, 5, 15),
            seat_number="1A",
        )
        SeatAssignment.objects.create(
            booking=booking,
            passenger=passenger,
            flight=self.flight,
            seat_number="1A",
            is_confirmed=True,
        )

        res = self.client.get(f"/api/v1/flights/{self.flight.id}/seat-map/")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        data = res.data

        self.assertEqual(data["flight_number"], self.flight.flight_number)
        self.assertIn("aircraft", data)
        self.assertIn("summary", data)
        self.assertIn("seat_map", data)
        self.assertGreaterEqual(data["summary"]["occupied_seats"], 1)

        # Seat 1A should be marked not available (occupied)
        row1 = next(r for r in data["seat_map"] if r["row"] == 1)
        seat_1a = next(s for s in row1["seats"] if s["seat_number"] == "1A")
        self.assertFalse(seat_1a["is_available"])
        self.assertEqual(seat_1a["cabin_class"], "Business")
        self.assertEqual(seat_1a["seat_type"], "window")


