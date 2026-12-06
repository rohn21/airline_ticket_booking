from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

from asgiref.sync import async_to_sync
from channels.testing import WebsocketCommunicator
from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APIClient, APITransactionTestCase
from rest_framework_simplejwt.tokens import AccessToken

from bookings.models import Booking, BookingStatus, Passenger, PaymentStatus
from config.asgi import application
from flights.models import Aircraft, Airline, Airport, FareClass, FareRule, Flight, Route
from notifications.models import Notification, NotificationChannel, NotificationStatus
from notifications.services.notification_service import NotificationService
from notifications.services.realtime_service import RealtimeService
from payments.services.payment_service import PaymentService

User = get_user_model()


class WebSocketTests(APITransactionTestCase):
    """End-to-end tests for Phase 9 ASGI/WebSocket consumers, JWT auth, and real-time hooks."""

    def setUp(self):
        self.user = User.objects.create_user(
            email="wsuser@example.com",
            password="WsPassword123!",
        )
        self.admin = User.objects.create_superuser(
            email="wsadmin@example.com",
            password="WsAdminPassword123!",
        )
        self.token = str(AccessToken.for_user(self.user))

        self.origin = Airport.objects.create(code="DEL", name="Delhi", city="Delhi", country="India")
        self.destination = Airport.objects.create(code="BOM", name="Mumbai", city="Mumbai", country="India")
        self.airline = Airline.objects.create(code="AI", name="Air India", country="India")
        self.aircraft = Aircraft.objects.create(
            registration="VT-WS01",
            model="A320neo",
            seat_capacity=180,
        )
        self.route = Route.objects.create(
            origin=self.origin,
            destination=self.destination,
            flight_type="domestic",
            distance_km=Decimal("1150.00"),
            estimated_duration=timedelta(minutes=130),
        )
        dep = timezone.now() + timedelta(days=2)
        self.flight = Flight.objects.create(
            flight_number="AI505",
            airline=self.airline,
            route=self.route,
            aircraft=self.aircraft,
            departure_time=dep,
            arrival_time=dep + timedelta(hours=2, minutes=10),
            status="scheduled",
            total_seats=180,
            seats_available=180,
            gate="A1",
            terminal="T3",
        )
        self.fare_class = FareClass.objects.create(code="Y", name="Economy")
        self.fare_rule = FareRule.objects.create(
            flight=self.flight,
            fare_class=self.fare_class,
            price=Decimal("5000.00"),
            refundable=True,
        )

    def test_notifications_ws_rejects_unauthenticated_and_invalid_token(self):
        async def scenario():
            comm_no_token = WebsocketCommunicator(application, "/ws/notifications/")
            connected, code = await comm_no_token.connect()
            self.assertFalse(connected)
            self.assertEqual(code, 4001)

            comm_bad_token = WebsocketCommunicator(application, "/ws/notifications/?token=invalid.jwt.token")
            connected_bad, code_bad = await comm_bad_token.connect()
            self.assertFalse(connected_bad)
            self.assertEqual(code_bad, 4001)

        async_to_sync(scenario)()

    def test_notifications_ws_connect_query_token_and_actions(self):
        n1 = Notification.objects.create(
            user=self.user,
            channel=NotificationChannel.IN_APP,
            subject="Alert 1",
            body="Body 1",
            status=NotificationStatus.SENT,
        )
        Notification.objects.create(
            user=self.user,
            channel=NotificationChannel.IN_APP,
            subject="Alert 2",
            body="Body 2",
            status=NotificationStatus.SENT,
        )

        async def scenario():
            communicator = WebsocketCommunicator(application, f"/ws/notifications/?token={self.token}")
            connected, _ = await communicator.connect()
            self.assertTrue(connected)

            hello = await communicator.receive_json_from()
            self.assertEqual(hello["type"], "connection_established")
            self.assertEqual(hello["user_id"], str(self.user.id))
            self.assertEqual(hello["unread_count"], 2)

            await communicator.send_json_to({"action": "ping"})
            pong = await communicator.receive_json_from()
            self.assertEqual(pong["type"], "pong")

            await communicator.send_json_to({"action": "mark_read", "notification_id": str(n1.id)})
            read_ack = await communicator.receive_json_from()
            self.assertEqual(read_ack["type"], "notification_read")
            self.assertEqual(read_ack["unread_count"], 1)

            await communicator.send_json_to({"action": "mark_all_read"})
            all_ack = await communicator.receive_json_from()
            self.assertEqual(all_ack["type"], "all_notifications_read")
            self.assertEqual(all_ack["updated_count"], 1)
            self.assertEqual(all_ack["unread_count"], 0)

            await communicator.disconnect()

        async_to_sync(scenario)()

    @patch("notifications.tasks.send_notification_task.delay")
    def test_notifications_ws_receives_in_app_push_via_header_auth(self, mock_delay):
        from channels.db import database_sync_to_async

        async def scenario():
            communicator = WebsocketCommunicator(
                application,
                "/ws/notifications/",
                headers=[(b"authorization", f"Bearer {self.token}".encode())],
            )
            connected, _ = await communicator.connect()
            self.assertTrue(connected)
            await communicator.receive_json_from()  # connection_established

            await database_sync_to_async(NotificationService.send)(
                user=self.user,
                channel=NotificationChannel.IN_APP,
                custom_subject="Gate Changed",
                custom_body="Your flight AI505 moved to Gate B4.",
                reference_type="flight",
                reference_id=self.flight.id,
            )

            pushed = await communicator.receive_json_from()
            self.assertEqual(pushed["type"], "notification")
            self.assertEqual(pushed["notification"]["subject"], "Gate Changed")
            self.assertEqual(pushed["unread_count"], 1)

            await communicator.disconnect()

        async_to_sync(scenario)()
        mock_delay.assert_called_once()

    def test_flights_ws_dynamic_subscribe_and_unsubscribe(self):
        async def scenario():
            comm = WebsocketCommunicator(application, "/ws/flights/")
            self.assertTrue((await comm.connect())[0])
            await comm.receive_json_from()

            await comm.send_json_to({"action": "subscribe", "flight_id": str(self.flight.id)})
            sub_ack = await comm.receive_json_from()
            self.assertEqual(sub_ack["type"], "subscribed")
            self.assertEqual(sub_ack["flight_id"], str(self.flight.id))

            await comm.send_json_to({"action": "unsubscribe", "flight_id": str(self.flight.id)})
            unsub_ack = await comm.receive_json_from()
            self.assertEqual(unsub_ack["type"], "unsubscribed")

            await comm.disconnect()

        async_to_sync(scenario)()

    def test_flights_ws_receives_live_flight_updates_on_api_patch(self):
        client = APIClient()
        client.force_authenticate(user=self.admin)

        async def scenario():
            board_comm = WebsocketCommunicator(application, "/ws/flights/")
            detail_comm = WebsocketCommunicator(application, f"/ws/flights/{self.flight.id}/")

            c1, _ = await board_comm.connect()
            c2, _ = await detail_comm.connect()
            self.assertTrue(c1)
            self.assertTrue(c2)

            hello_board = await board_comm.receive_json_from()
            hello_detail = await detail_comm.receive_json_from()
            self.assertEqual(hello_board["channel"], "flights_live")
            self.assertEqual(hello_detail["flight_id"], str(self.flight.id))

            await board_comm.send_json_to({"action": "ping"})
            self.assertEqual((await board_comm.receive_json_from())["type"], "pong")

            from channels.db import database_sync_to_async

            def patch_flight():
                return client.patch(
                    f"/api/v1/flights/{self.flight.id}/",
                    {"status": "delayed", "gate": "C9"},
                    format="json",
                )

            with patch("flights.tasks.refresh_flight_cache.delay"), \
                 patch("flights.tasks.refresh_flight_fare_rules.delay"), \
                 patch("flights.tasks.create_flight_audit_log.delay"):
                resp = await database_sync_to_async(patch_flight)()

            self.assertEqual(resp.status_code, status.HTTP_200_OK)

            board_msg = await board_comm.receive_json_from()
            detail_msg = await detail_comm.receive_json_from()
            for msg in (board_msg, detail_msg):
                self.assertEqual(msg["type"], "flight_update")
                self.assertEqual(msg["event"], "flight_updated")
                self.assertEqual(msg["status"], "delayed")
                self.assertEqual(msg["gate"], "C9")

            await board_comm.disconnect()
            await detail_comm.disconnect()

        async_to_sync(scenario)()

    def test_booking_checkin_and_payment_push_realtime_events(self):
        booking = Booking.objects.create(
            user=self.user,
            flight=self.flight,
            fare_rule=self.fare_rule,
            total_passengers=1,
            total_amount=Decimal("5000.00"),
            currency="INR",
            contact_email="wsuser@example.com",
            booking_status=BookingStatus.HELD,
            payment_status=PaymentStatus.PENDING,
            expires_at=timezone.now() + timedelta(minutes=15),
        )
        passenger = Passenger.objects.create(
            booking=booking,
            passenger_type="adult",
            first_name="Asha",
            last_name="Verma",
            date_of_birth="1994-03-15",
        )
        payment = PaymentService.create_payment_order(booking=booking, user=self.user)

        client = APIClient()
        client.force_authenticate(user=self.user)

        async def scenario():
            user_comm = WebsocketCommunicator(application, f"/ws/notifications/?token={self.token}")
            flight_comm = WebsocketCommunicator(application, f"/ws/flights/{self.flight.id}/")

            self.assertTrue((await user_comm.connect())[0])
            self.assertTrue((await flight_comm.connect())[0])
            await user_comm.receive_json_from()
            await flight_comm.receive_json_from()

            from channels.db import database_sync_to_async

            with patch("bookings.tasks.send_booking_confirmed_email.delay"), \
                 patch("bookings.tasks.generate_ticket_artifact.delay"), \
                 patch("flights.tasks.refresh_flight_cache.delay"):
                await database_sync_to_async(PaymentService.verify_and_capture_payment)(
                    order_id=payment.order_id,
                )

            pay_msg = await user_comm.receive_json_from()
            book_msg = await user_comm.receive_json_from()
            self.assertEqual(pay_msg["type"], "payment_event")
            self.assertEqual(pay_msg["event"], "payment_success")
            self.assertEqual(book_msg["type"], "booking_event")
            self.assertEqual(book_msg["event"], "booking_confirmed")

            def do_checkin():
                return client.post(
                    f"/api/v1/bookings/{booking.id}/check-in/",
                    {"seats": [{"passenger_id": str(passenger.id), "seat_number": "12A"}]},
                    format="json",
                )

            resp = await database_sync_to_async(do_checkin)()
            self.assertEqual(resp.status_code, status.HTTP_200_OK)

            checkin_user_msg = await user_comm.receive_json_from()
            seat_flight_msg = await flight_comm.receive_json_from()
            self.assertEqual(checkin_user_msg["type"], "booking_event")
            self.assertEqual(checkin_user_msg["event"], "check_in_completed")
            self.assertEqual(seat_flight_msg["type"], "seat_map_update")
            self.assertEqual(seat_flight_msg["seats_changed"], ["12A"])

            await user_comm.disconnect()
            await flight_comm.disconnect()

        async_to_sync(scenario)()

    def test_realtime_service_handles_missing_or_failing_channel_layer(self):
        with patch("notifications.services.realtime_service.get_channel_layer", return_value=None):
            self.assertFalse(RealtimeService.push_flight_update(self.flight))

        with patch("notifications.services.realtime_service.get_channel_layer", side_effect=RuntimeError("Redis down")):
            self.assertFalse(RealtimeService.push_flight_update(self.flight))
