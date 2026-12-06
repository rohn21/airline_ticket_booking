from decimal import Decimal
from unittest.mock import patch
from tests.base import BaseTestCase
from flights.tasks import (
    refresh_flight_cache,
    refresh_flight_fare_rules,
    create_flight_audit_log,
    bulk_refresh_flights,
)


class FlightTaskTests(BaseTestCase):
    """
    Tests for flights Celery asynchronous tasks.
    """

    def setUp(self):
        self.stack = self.create_flight_stack(
            origin_code="DEL",
            destination_code="BOM",
            airline_code="AI",
            flight_number="AI101",
            price=Decimal("5000.00"),
        )
        self.flight = self.stack["flight"]

    @patch("flights.tasks.warm_flight_detail_cache.delay")
    @patch("flights.tasks.warm_flight_list_cache.delay")
    def test_refresh_flight_cache_chain(self, mock_list_delay, mock_detail_delay):
        """F-T-01: refresh_flight_cache triggers warming delay tasks."""
        res = refresh_flight_cache(str(self.flight.id))
        self.assertEqual(res["status"], "refresh_queued")
        self.assertEqual(res["flight_id"], str(self.flight.id))
        mock_detail_delay.assert_called_once_with(str(self.flight.id))
        mock_list_delay.assert_called_once()

    def test_refresh_flight_fare_rules(self):
        """Verify refresh_flight_fare_rules task execution."""
        res = refresh_flight_fare_rules(str(self.flight.id))
        self.assertEqual(res["status"], "fare_rules_refreshed")

    def test_create_flight_audit_log(self):
        """F-T-03: create_flight_audit_log logs without exception."""
        res = create_flight_audit_log(
            str(self.flight.id),
            "FLIGHT_CREATED",
            {"flight_number": "AI101"},
        )
        self.assertEqual(res["event_name"], "FLIGHT_CREATED")
        self.assertEqual(res["flight_id"], str(self.flight.id))

    @patch("flights.tasks.warm_flight_list_cache.delay")
    def test_bulk_refresh_flights(self, mock_list_delay):
        """F-T-02: bulk_refresh_flights triggers list cache refresh and populates flight detail cache."""
        flight_ids = [str(self.flight.id)]
        res = bulk_refresh_flights(flight_ids)
        self.assertEqual(res["status"], "bulk_refreshed")
        self.assertEqual(len(res["flight_ids"]), 1)
        mock_list_delay.assert_called_once()
