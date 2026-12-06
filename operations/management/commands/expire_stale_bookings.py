from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from bookings.models import Booking, BookingStatus, BookingAudit
from flights.models import Flight
from flights.tasks import refresh_flight_cache


class Command(BaseCommand):
    help = "Scans for held bookings whose hold window has elapsed, releases reserved seats, and updates booking status to EXPIRED."

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Show which bookings would be expired without altering database state.",
        )
        parser.add_argument(
            "--batch-size",
            type=int,
            default=100,
            help="Maximum number of expired bookings to process in a single invocation (default: 100).",
        )

    def handle(self, *args, **options):
        dry_run = options["dry_run"]
        batch_size = options["batch_size"]
        now = timezone.now()

        stale_qs = Booking.objects.filter(
            booking_status=BookingStatus.HELD,
            expires_at__lt=now,
            is_deleted=False,
        ).order_by("expires_at")[:batch_size]

        candidate_ids = list(stale_qs.values_list("id", flat=True))
        if not candidate_ids:
            self.stdout.write(self.style.SUCCESS("No stale held bookings found requiring expiration."))
            return

        self.stdout.write(
            self.style.NOTICE(
                f"Found {len(candidate_ids)} stale held bookings past expiry timestamp (dry_run={dry_run})."
            )
        )

        if dry_run:
            for b in Booking.objects.filter(id__in=candidate_ids):
                self.stdout.write(f"  [WOULD EXPIRE] PNR: {b.pnr}, Expired At: {b.expires_at}, Passengers: {b.total_passengers}")
            self.stdout.write(self.style.SUCCESS("Dry run finished. No changes committed."))
            return

        expired_count = 0
        flights_to_refresh = set()

        for b_id in candidate_ids:
            with transaction.atomic():
                try:
                    booking = (
                        Booking.objects
                        .select_for_update()
                        .filter(id=b_id, booking_status=BookingStatus.HELD)
                        .first()
                    )
                    if not booking:
                        continue

                    flight = (
                        Flight.objects
                        .select_for_update()
                        .filter(id=booking.flight_id)
                        .first()
                    )

                    # Release seats back to flight
                    if flight:
                        flight.release_seats(booking.total_passengers)
                        flights_to_refresh.add(flight.id)

                    booking.booking_status = BookingStatus.EXPIRED
                    booking.save(update_fields=["booking_status", "updated_at"])

                    BookingAudit.objects.create(
                        booking=booking,
                        action="booking_expired",
                        note="15-minute unpaid hold window expired via expire_stale_bookings command",
                        metadata={
                            "reason": "15-minute unpaid hold window expired via expire_stale_bookings command",
                            "seats_released": booking.total_passengers,
                            "expired_at": now.isoformat(),
                        },
                    )

                    expired_count += 1
                    self.stdout.write(f"  ✓ Expired PNR: {booking.pnr} (released {booking.total_passengers} seat(s))")

                except Exception as exc:
                    self.stdout.write(self.style.ERROR(f"Error expiring booking {b_id}: {str(exc)}"))

        # Refresh cached flight availability
        for flight_id in flights_to_refresh:
            try:
                refresh_flight_cache.delay(flight_id)
            except Exception:
                pass

        self.stdout.write(
            self.style.SUCCESS(
                f"Successfully expired {expired_count} stale bookings and restored seat inventories."
            )
        )
