import uuid
from django.utils import timezone
from tests.base import BaseTestCase
from flights.models import Airport


class BaseModelTests(BaseTestCase):
    """
    Tests for core BaseModel functionality: UUID PK, soft-delete, restore,
    timestamp management, and soft-delete latency benchmarks.
    """

    def setUp(self):
        self.airport = Airport.objects.create(
            name="Sardar Vallabhbhai Patel International",
            code="AMD",
            city="Ahmedabad",
            country="India",
        )

    def test_uuid_primary_key(self):
        """C-01: Verify id is a valid UUID4 instance."""
        self.assertIsInstance(self.airport.id, uuid.UUID)
        self.assertEqual(len(str(self.airport.id)), 36)

    def test_soft_delete_sets_flag(self):
        """C-02: Verify instance.delete() sets is_deleted=True and deleted_at timestamp."""
        self.assertFalse(self.airport.is_deleted)
        self.assertIsNone(self.airport.deleted_at)

        self.airport.delete()

        self.airport.refresh_from_db()
        self.assertTrue(self.airport.is_deleted)
        self.assertIsNotNone(self.airport.deleted_at)
        self.assertLessEqual(self.airport.deleted_at, timezone.now())

    def test_soft_delete_no_db_row_removed(self):
        """C-03: Verify row remains in database after soft-delete."""
        airport_id = self.airport.id
        self.airport.delete()

        # Row still exists in table
        raw_count = Airport.objects.filter(id=airport_id).count()
        self.assertEqual(raw_count, 1)

    def test_restore_clears_fields(self):
        """C-04: Verify restore() resets is_deleted to False and deleted_at to None."""
        self.airport.delete()
        self.airport.refresh_from_db()
        self.assertTrue(self.airport.is_deleted)

        self.airport.restore()
        self.airport.refresh_from_db()

        self.assertFalse(self.airport.is_deleted)
        self.assertIsNone(self.airport.deleted_at)

    def test_timestamps_auto_set(self):
        """C-06: Verify created_at and updated_at are populated and updated properly."""
        self.assertIsNotNone(self.airport.created_at)
        self.assertIsNotNone(self.airport.updated_at)

        old_updated_at = self.airport.updated_at
        self.airport.name = "Ahmedabad International Airport"
        self.airport.save()
        self.airport.refresh_from_db()

        self.assertGreaterEqual(self.airport.updated_at, old_updated_at)

    def test_batch_soft_delete_restore_latency(self):
        """C-07 (Perf): Baseline benchmark for batch soft-delete and restore latency."""
        airports = [
            Airport(
                name=f"Airport {i}",
                code=f"A{i:02d}",
                city=f"City {i}",
                country="India",
            )
            for i in range(20)
        ]
        Airport.objects.bulk_create(airports)
        all_created = list(Airport.objects.filter(code__startswith="A"))

        # Measure batch soft-delete latency
        def batch_delete():
            for a in all_created:
                a.delete()

        _, delete_duration_ms = self.measure_latency(batch_delete)
        self.assertLessEqual(delete_duration_ms, 500.0, f"Batch delete too slow: {delete_duration_ms}ms")

        # Measure batch restore latency
        def batch_restore():
            for a in all_created:
                a.restore()

        _, restore_duration_ms = self.measure_latency(batch_restore)
        self.assertLessEqual(restore_duration_ms, 500.0, f"Batch restore too slow: {restore_duration_ms}ms")
