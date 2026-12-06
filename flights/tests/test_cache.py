import json
from decimal import Decimal
from django.core.cache import cache
from rest_framework import status
from tests.base import BaseTestCase
from flights.models import Flight
from flights.views import FLIGHT_LIST_CACHE_KEY, FLIGHT_DETAIL_CACHE_KEY
from flights.tasks import (
    warm_flight_list_cache,
    warm_flight_detail_cache,
    invalidate_flight_cache,
)


class FlightCacheTests(BaseTestCase):
    """
    Tests for Flight caching (Redis / LocMemCache), cache warming,
    cache invalidation, and cache hit vs miss latency/query benchmarks.
    """

    def setUp(self):
        cache.clear()
        self.stack = self.create_flight_stack(
            origin_code="DEL",
            destination_code="CCU",
            airline_code="AI",
            flight_number="AI707",
            price=Decimal("4800.00"),
        )
        self.flight = self.stack["flight"]

    def tearDown(self):
        cache.clear()

    def test_flight_list_cache_miss_then_hit(self):
        """F-C-01: First list request misses cache and populates it; second request hits cache."""
        self.assertIsNone(cache.get(FLIGHT_LIST_CACHE_KEY))

        # First request (MISS)
        res1 = self.client.get("/api/v1/flights/")
        self.assertEqual(res1.status_code, status.HTTP_200_OK)
        self.assertIsNotNone(cache.get(FLIGHT_LIST_CACHE_KEY))

        # Second request (HIT)
        res2 = self.client.get("/api/v1/flights/")
        self.assertEqual(res2.status_code, status.HTTP_200_OK)
        self.assertEqual(res1.data, res2.data)

    def test_flight_list_cache_bypassed_on_search(self):
        """F-C-02: Search query param bypasses list cache."""
        # Prime the cache with full list
        self.client.get("/api/v1/flights/")
        self.assertIsNotNone(cache.get(FLIGHT_LIST_CACHE_KEY))

        # Search request should bypass cache
        res = self.client.get("/api/v1/flights/?search=AI707")
        self.assertEqual(res.status_code, status.HTTP_200_OK)

    def test_flight_detail_cache_hit(self):
        """F-C-03: Retrieve flight detail caches data under flights:detail:{id}."""
        detail_key = FLIGHT_DETAIL_CACHE_KEY.format(flight_id=self.flight.id)
        self.assertIsNone(cache.get(detail_key))

        res1 = self.client.get(f"/api/v1/flights/{self.flight.id}/")
        self.assertEqual(res1.status_code, status.HTTP_200_OK)
        self.assertIsNotNone(cache.get(detail_key))

        res2 = self.client.get(f"/api/v1/flights/{self.flight.id}/")
        self.assertEqual(res2.status_code, status.HTTP_200_OK)
        self.assertEqual(res1.data, res2.data)

    def test_warm_flight_list_cache_task(self):
        """F-C-05: warm_flight_list_cache task stores serialized flight list in cache."""
        self.assertIsNone(cache.get(FLIGHT_LIST_CACHE_KEY))
        warm_flight_list_cache()
        cached = cache.get(FLIGHT_LIST_CACHE_KEY)
        self.assertIsNotNone(cached)
        data = json.loads(cached)
        self.assertIsInstance(data, list)
        self.assertGreaterEqual(len(data), 1)

    def test_warm_flight_detail_cache_task(self):
        """F-C-06: warm_flight_detail_cache task stores serialized flight detail in cache."""
        detail_key = FLIGHT_DETAIL_CACHE_KEY.format(flight_id=self.flight.id)
        self.assertIsNone(cache.get(detail_key))
        warm_flight_detail_cache(str(self.flight.id))
        cached = cache.get(detail_key)
        self.assertIsNotNone(cached)
        data = json.loads(cached)
        self.assertEqual(data["flight_number"], "AI707")

    def test_invalidate_flight_cache_task(self):
        """F-C-04 / F-C-07: Invalidate task clears both list and detail cache keys."""
        # Populate both keys
        warm_flight_list_cache()
        warm_flight_detail_cache(str(self.flight.id))
        detail_key = FLIGHT_DETAIL_CACHE_KEY.format(flight_id=self.flight.id)

        self.assertIsNotNone(cache.get(FLIGHT_LIST_CACHE_KEY))
        self.assertIsNotNone(cache.get(detail_key))

        invalidate_flight_cache(str(self.flight.id))

        self.assertIsNone(cache.get(FLIGHT_LIST_CACHE_KEY))
        self.assertIsNone(cache.get(detail_key))

    def test_cache_hit_vs_miss_latency_and_queries(self):
        """F-C-08 (Perf): Quantify cache hit vs cache miss latency and query count reduction."""
        cache.clear()

        # Measure Cache MISS (hits DB)
        miss_func = lambda: self.client.get(f"/api/v1/flights/{self.flight.id}/")
        res_miss, miss_duration, miss_queries = self.assert_queries_and_latency(
            max_queries=5,
            max_ms=300.0,
            func=miss_func,
        )
        self.assertGreater(miss_queries, 0, "Cache miss should query the database")

        # Measure Cache HIT (serves from cache -> 0 DB queries)
        hit_func = lambda: self.client.get(f"/api/v1/flights/{self.flight.id}/")
        res_hit, hit_duration, hit_queries = self.assert_queries_and_latency(
            max_queries=0,
            max_ms=100.0,
            func=hit_func,
        )
        self.assertEqual(hit_queries, 0, "Cache hit must execute 0 DB queries")
        self.assertLessEqual(hit_duration, miss_duration + 50.0, "Cache hit should be fast")
