import logging
from typing import Any, Dict, List, Optional

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.utils import timezone

logger = logging.getLogger(__name__)


class RealtimeService:
    """
    Non-blocking facade for pushing real-time WebSocket events via Django Channels.
    Failures are logged and swallowed so WebSocket dispatch never breaks core transactions.
    """

    @staticmethod
    def _group_send(group_name: str, event_type: str, payload: Dict[str, Any]) -> bool:
        try:
            channel_layer = get_channel_layer()
            if channel_layer is None:
                return False
            async_to_sync(channel_layer.group_send)(
                group_name,
                {
                    "type": event_type,
                    "payload": payload,
                },
            )
            return True
        except Exception as exc:
            logger.warning("Realtime broadcast failed for group '%s': %s", group_name, exc)
            return False

    @classmethod
    def push_user_notification(cls, notification, unread_count: Optional[int] = None) -> bool:
        if not getattr(notification, "user_id", None):
            return False

        if unread_count is None:
            from notifications.models import Notification

            unread_count = Notification.objects.filter(
                user_id=notification.user_id,
                is_deleted=False,
                read_at__isnull=True,
            ).count()

        payload = {
            "type": "notification",
            "notification": {
                "id": str(notification.id),
                "channel": notification.channel,
                "subject": notification.subject,
                "body": notification.body,
                "status": notification.status,
                "reference_type": notification.reference_type,
                "reference_id": str(notification.reference_id) if notification.reference_id else None,
                "metadata": notification.metadata or {},
                "created_at": notification.created_at.isoformat() if notification.created_at else None,
            },
            "unread_count": unread_count,
        }
        return cls._group_send(f"user_{notification.user_id}", "notification.push", payload)

    @classmethod
    def push_booking_event(
        cls,
        booking,
        event_name: str,
        extra: Optional[Dict[str, Any]] = None,
    ) -> bool:
        if not getattr(booking, "user_id", None):
            return False

        payload = {
            "type": "booking_event",
            "event": event_name,
            "booking_id": str(booking.id),
            "pnr": booking.pnr,
            "booking_status": booking.booking_status,
            "payment_status": booking.payment_status,
            "flight_id": str(booking.flight_id),
            "timestamp": timezone.now().isoformat(),
        }
        if extra:
            payload.update(extra)

        return cls._group_send(f"user_{booking.user_id}", "booking.event", payload)

    @classmethod
    def push_payment_event(
        cls,
        payment,
        event_name: str,
        extra: Optional[Dict[str, Any]] = None,
    ) -> bool:
        if not getattr(payment, "user_id", None):
            return False

        payload = {
            "type": "payment_event",
            "event": event_name,
            "payment_id": str(payment.id),
            "booking_id": str(payment.booking_id),
            "order_id": payment.order_id,
            "status": payment.status,
            "amount": str(payment.amount),
            "currency": payment.currency,
            "timestamp": timezone.now().isoformat(),
        }
        if extra:
            payload.update(extra)

        return cls._group_send(f"user_{payment.user_id}", "payment.event", payload)

    @classmethod
    def push_flight_update(
        cls,
        flight,
        event_name: str = "flight_updated",
        extra: Optional[Dict[str, Any]] = None,
    ) -> bool:
        flight_id = str(flight.id)
        payload = {
            "type": "flight_update",
            "event": event_name,
            "flight_id": flight_id,
            "flight_number": flight.flight_number,
            "status": flight.status,
            "gate": flight.gate,
            "terminal": flight.terminal,
            "departure_time": flight.departure_time.isoformat() if flight.departure_time else None,
            "arrival_time": flight.arrival_time.isoformat() if flight.arrival_time else None,
            "seats_available": flight.seats_available,
            "total_seats": flight.total_seats,
            "timestamp": timezone.now().isoformat(),
        }
        if extra:
            payload.update(extra)

        sent_detail = cls._group_send(f"flight_{flight_id}", "flight.update", payload)
        sent_board = cls._group_send("flights_live", "flight.update", payload)
        return sent_detail or sent_board

    @classmethod
    def push_seat_map_update(
        cls,
        flight,
        seats_changed: Optional[List[str]] = None,
        event_name: str = "seat_map_updated",
    ) -> bool:
        flight_id = str(flight.id)
        payload = {
            "type": "seat_map_update",
            "event": event_name,
            "flight_id": flight_id,
            "seats_available": flight.seats_available,
            "total_seats": flight.total_seats,
            "seats_changed": seats_changed or [],
            "timestamp": timezone.now().isoformat(),
        }
        return cls._group_send(f"flight_{flight_id}", "seat.map_update", payload)
