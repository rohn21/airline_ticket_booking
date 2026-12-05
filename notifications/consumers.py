import uuid

from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncJsonWebsocketConsumer
from django.db import transaction
from django.utils import timezone


class NotificationConsumer(AsyncJsonWebsocketConsumer):
    """
    Authenticated WebSocket consumer for user-specific real-time notifications,
    booking lifecycle updates, and payment status push events.
    """

    async def connect(self):
        user = self.scope.get("user")
        if not user or not user.is_authenticated:
            await self.close(code=4001)
            return

        self.user = user
        self.group_name = f"user_{self.user.id}"
        await self.channel_layer.group_add(self.group_name, self.channel_name)
        await self.accept()

        unread_count = await self._get_unread_count()
        await self.send_json(
            {
                "type": "connection_established",
                "user_id": str(self.user.id),
                "unread_count": unread_count,
            }
        )

    async def disconnect(self, close_code):
        if hasattr(self, "group_name"):
            await self.channel_layer.group_discard(self.group_name, self.channel_name)

    async def receive_json(self, content, **kwargs):
        action = content.get("action")
        if action == "ping":
            await self.send_json({"type": "pong"})
            return

        if action == "get_unread_count":
            unread_count = await self._get_unread_count()
            await self.send_json({"type": "unread_count", "unread_count": unread_count})
            return

        if action == "mark_read":
            notification_id = content.get("notification_id")
            if not notification_id:
                await self.send_json({"type": "error", "detail": "'notification_id' is required."})
                return
            updated, unread_count = await self._mark_read(str(notification_id))
            if not updated:
                await self.send_json({"type": "error", "detail": "Notification not found."})
                return
            await self.send_json(
                {
                    "type": "notification_read",
                    "notification_id": str(notification_id),
                    "unread_count": unread_count,
                }
            )
            return

        if action == "mark_all_read":
            updated_count = await self._mark_all_read()
            await self.send_json(
                {
                    "type": "all_notifications_read",
                    "updated_count": updated_count,
                    "unread_count": 0,
                }
            )
            return

        await self.send_json({"type": "error", "detail": f"Unknown action: {action}"})

    async def notification_push(self, event):
        await self.send_json(event["payload"])

    async def booking_event(self, event):
        await self.send_json(event["payload"])

    async def payment_event(self, event):
        await self.send_json(event["payload"])

    @database_sync_to_async
    def _get_unread_count(self) -> int:
        from notifications.models import Notification

        return Notification.objects.filter(
            user=self.user,
            is_deleted=False,
            read_at__isnull=True,
        ).count()

    @database_sync_to_async
    def _mark_read(self, notification_id: str):
        from notifications.models import Notification, NotificationStatus

        try:
            uuid.UUID(notification_id)
        except ValueError:
            return False, self._sync_unread_count()

        notification = Notification.objects.filter(
            id=notification_id,
            user=self.user,
            is_deleted=False,
        ).first()
        if not notification:
            return False, self._sync_unread_count()

        if not notification.read_at:
            notification.read_at = timezone.now()
            notification.status = NotificationStatus.READ
            notification.save(update_fields=["read_at", "status", "updated_at"])

        return True, self._sync_unread_count()

    @database_sync_to_async
    def _mark_all_read(self) -> int:
        from notifications.models import Notification, NotificationStatus

        now = timezone.now()
        with transaction.atomic():
            return (
                Notification.objects.filter(
                    user=self.user,
                    is_deleted=False,
                    read_at__isnull=True,
                ).update(
                    read_at=now,
                    status=NotificationStatus.READ,
                    updated_at=now,
                )
            )

    def _sync_unread_count(self) -> int:
        from notifications.models import Notification

        return Notification.objects.filter(
            user=self.user,
            is_deleted=False,
            read_at__isnull=True,
        ).count()


class FlightConsumer(AsyncJsonWebsocketConsumer):
    """
    Public WebSocket consumer for live flight status, availability, and seat map updates.
    Supports both the global flight board (ws/flights/) and single-flight streams
    (ws/flights/<flight_id>/), plus dynamic subscribe/unsubscribe commands.
    """

    async def connect(self):
        flight_id = self.scope.get("url_route", {}).get("kwargs", {}).get("flight_id")
        self.groups_joined = set()

        if flight_id:
            group_name = f"flight_{flight_id}"
            channel_mode = "flight"
        else:
            group_name = "flights_live"
            channel_mode = "flights_live"

        await self.channel_layer.group_add(group_name, self.channel_name)
        self.groups_joined.add(group_name)
        await self.accept()

        await self.send_json(
            {
                "type": "connection_established",
                "channel": channel_mode,
                "flight_id": str(flight_id) if flight_id else None,
            }
        )

    async def disconnect(self, close_code):
        for group_name in getattr(self, "groups_joined", set()):
            await self.channel_layer.group_discard(group_name, self.channel_name)

    async def receive_json(self, content, **kwargs):
        action = content.get("action")
        if action == "ping":
            await self.send_json({"type": "pong"})
            return

        if action in ("subscribe", "unsubscribe"):
            raw_flight_id = content.get("flight_id")
            try:
                normalized_id = str(uuid.UUID(str(raw_flight_id)))
            except (ValueError, TypeError):
                await self.send_json({"type": "error", "detail": "Valid 'flight_id' UUID is required."})
                return

            group_name = f"flight_{normalized_id}"
            if action == "subscribe":
                await self.channel_layer.group_add(group_name, self.channel_name)
                self.groups_joined.add(group_name)
                await self.send_json({"type": "subscribed", "flight_id": normalized_id})
            else:
                await self.channel_layer.group_discard(group_name, self.channel_name)
                self.groups_joined.discard(group_name)
                await self.send_json({"type": "unsubscribed", "flight_id": normalized_id})
            return

        await self.send_json({"type": "error", "detail": f"Unknown action: {action}"})

    async def flight_update(self, event):
        await self.send_json(event["payload"])

    async def seat_map_update(self, event):
        await self.send_json(event["payload"])
