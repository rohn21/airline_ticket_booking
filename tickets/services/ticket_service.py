import os
import logging
import tempfile
from django.conf import settings
from bookings.models import Booking
from tickets.services.pdf_service import PDFService
from tickets.services.qr_service import QRService

logger = logging.getLogger(__name__)


class TicketService:
    @staticmethod
    def _resolve_tickets_dir() -> tuple[str, bool]:
        """
        Returns (tickets_dir, is_media_root).
        Uses MEDIA_ROOT/tickets when writable; falls back to system temp dir if MEDIA_ROOT
        has restrictive permissions (e.g., root-owned Docker bind mount in local dev).
        """
        media_tickets_dir = os.path.join(settings.MEDIA_ROOT, "tickets")
        try:
            os.makedirs(media_tickets_dir, exist_ok=True)
            if os.access(media_tickets_dir, os.W_OK):
                return media_tickets_dir, True
        except OSError as exc:
            logger.warning("MEDIA_ROOT tickets dir not writable (%s); using temp fallback.", exc)

        fallback_dir = os.path.join(tempfile.gettempdir(), "aeroway_tickets")
        os.makedirs(fallback_dir, exist_ok=True)
        return fallback_dir, False

    @staticmethod
    def get_ticket_file_path(pnr: str) -> str:
        """Returns existing ticket PDF path in MEDIA_ROOT or fallback temp dir."""
        filename = f"ticket_{pnr}.pdf"
        media_path = os.path.join(settings.MEDIA_ROOT, "tickets", filename)
        if os.path.exists(media_path):
            return media_path
        fallback_path = os.path.join(tempfile.gettempdir(), "aeroway_tickets", filename)
        if os.path.exists(fallback_path):
            return fallback_path
        return media_path

    @staticmethod
    def generate_pdf_bytes(booking: Booking) -> bytes:
        passengers_data = []
        for p in booking.passengers.all():
            passengers_data.append({
                "name": f"{p.first_name} {p.last_name}",
                "seat": p.seat_number or "Unassigned",
                "type": p.get_passenger_type_display(),
            })

        context = {
            "pnr": booking.pnr,
            "qr_payload": QRService.build_boarding_pass_payload(booking),
            "airline_name": booking.flight.airline.name,
            "airline_code": booking.flight.airline.code,
            "flight_number": booking.flight.flight_number,
            "origin": f"{booking.flight.route.origin.code} ({booking.flight.route.origin.city})",
            "destination": f"{booking.flight.route.destination.code} ({booking.flight.route.destination.city})",
            "departure_time": booking.flight.departure_time.strftime("%d %b %Y, %H:%M"),
            "arrival_time": booking.flight.arrival_time.strftime("%d %b %Y, %H:%M"),
            "gate": booking.flight.gate or "TBD",
            "terminal": booking.flight.terminal or "TBD",
            "fare_class": booking.fare_rule.fare_class.name,
            "passengers": passengers_data,
            "total_amount": str(booking.total_amount),
            "currency": booking.currency,
            "status": booking.get_booking_status_display(),
        }
        return PDFService.generate_ticket_pdf(context)

    @staticmethod
    def generate_and_save(booking_id: str, force_regenerate: bool = False) -> str:
        """
        Builds ticket PDF for the booking, saves it to media/tickets/ticket_{pnr}.pdf
        (or temp fallback if MEDIA_ROOT is not writable), updates Booking.ticket_url,
        and returns the relative media URL.
        """
        try:
            booking = Booking.objects.select_related(
                "flight",
                "flight__airline",
                "flight__route__origin",
                "flight__route__destination",
                "fare_rule__fare_class",
            ).prefetch_related("passengers").get(id=booking_id)
        except Booking.DoesNotExist:
            logger.error("Booking %s not found for ticket generation.", booking_id)
            raise ValueError(f"Booking {booking_id} not found")

        existing_path = TicketService.get_ticket_file_path(booking.pnr)

        # Pre-check: if ticket is already generated and present on disk, return existing media URL
        if booking.ticket_url and os.path.exists(existing_path) and not force_regenerate:
            logger.info("Using cached ticket PDF for booking %s at %s", booking.pnr, booking.ticket_url)
            return booking.ticket_url

        pdf_bytes = TicketService.generate_pdf_bytes(booking)

        tickets_dir, _ = TicketService._resolve_tickets_dir()
        filename = f"ticket_{booking.pnr}.pdf"
        full_path = os.path.join(tickets_dir, filename)
        with open(full_path, "wb") as f:
            f.write(pdf_bytes)

        relative_path = f"tickets/{filename}"
        media_url = f"{settings.MEDIA_URL.rstrip('/')}/{relative_path}"
        booking.ticket_url = media_url
        booking.save(update_fields=["ticket_url", "updated_at"])

        logger.info("Generated ticket PDF for booking %s at %s", booking.pnr, full_path)
        return media_url
