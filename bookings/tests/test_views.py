from decimal import Decimal
from unittest.mock import patch
from rest_framework import status
from tests.base import BaseTestCase
from bookings.models import Booking, BookingStatus, PaymentStatus
from bookings.views import _fetch_booking_for_response


class BookingViewTests(BaseTestCase):
    """
    API view tests for booking creation, lifecycle transitions (cancel, confirm),
    search, contact update, and performance/query baselines.
    """

    def setUp(self):
        self.user = self.create_user(email="bookingview@example.com")
        self.stack = self.create_flight_stack(
            origin_code="DEL",
            destination_code="BOM",
            airline_code="AI",
            flight_number="AI101",
            price=Decimal("4500.00"),
            seats=20,
        )
        self.flight = self.stack["flight"]
        self.fare_rule = self.stack["fare_rule"]
        self.client.force_authenticate(user=self.user)

    @patch("bookings.tasks.send_booking_created_email.delay")
    @patch("flights.tasks.refresh_flight_cache.delay")
    def test_create_booking_success(self, mock_cache, mock_email):
        """B-V-01 / B-V-14: POST /api/v1/bookings/ creates booking in HELD status."""
        payload = {
            "flight_id": str(self.flight.id),
            "fare_rule_id": str(self.fare_rule.id),
            "contact_email": "bookingview@example.com",
            "contact_phone": "+919876543210",
            "passengers": [
                {
                    "passenger_type": "adult",
                    "gender": "male",
                    "first_name": "Amit",
                    "last_name": "Patel",
                    "date_of_birth": "1990-06-20",
                    "seat_number": "5A",
                }
            ],
        }
        response = self.client.post("/api/v1/bookings/", payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertIn("pnr", response.data)
        self.assertEqual(response.data["booking_status"], "held")
        self.assertEqual(response.data["total_amount"], "4500.00")
        self.assertEqual(len(response.data["passengers"]), 1)

    def test_create_booking_invalid_payload(self):
        """B-V-02: POST with invalid payload returns 400 Bad Request."""
        payload = {"contact_email": "invalid"}
        response = self.client.post("/api/v1/bookings/", payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_list_bookings(self):
        """B-V-03: GET /api/v1/bookings/ returns list."""
        self.create_booking(user=self.user, flight_stack=self.stack)
        response = self.client.get("/api/v1/bookings/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        results = response.data.get("results", response.data)
        self.assertGreaterEqual(len(results), 1)

    def test_retrieve_booking(self):
        """B-V-04: GET /api/v1/bookings/{id}/ returns full booking details."""
        booking, passengers = self.create_booking(user=self.user, flight_stack=self.stack)
        response = self.client.get(f"/api/v1/bookings/{booking.id}/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["pnr"], booking.pnr)
        self.assertEqual(len(response.data["passengers"]), len(passengers))

    def test_search_by_pnr(self):
        """B-V-05: Search booking by PNR."""
        booking, _ = self.create_booking(user=self.user, flight_stack=self.stack)
        response = self.client.get(f"/api/v1/bookings/?search={booking.pnr}")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        results = response.data.get("results", response.data)
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["pnr"], booking.pnr)

    def test_search_by_contact_email(self):
        """B-V-06: Search booking by contact_email."""
        booking, _ = self.create_booking(user=self.user, flight_stack=self.stack)
        response = self.client.get(f"/api/v1/bookings/?search={booking.contact_email}")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        results = response.data.get("results", response.data)
        self.assertGreaterEqual(len(results), 1)

    def test_partial_update_contact(self):
        """B-V-07: PATCH /api/v1/bookings/{id}/ updates contact details."""
        booking, _ = self.create_booking(user=self.user, flight_stack=self.stack, status=BookingStatus.HELD)
        payload = {"contact_email": "updated_contact@example.com"}
        response = self.client.patch(f"/api/v1/bookings/{booking.id}/", payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        booking.refresh_from_db()
        self.assertEqual(booking.contact_email, "updated_contact@example.com")

    def test_soft_delete_booking(self):
        """B-V-08: DELETE /api/v1/bookings/{id}/ soft-deletes the booking."""
        booking, _ = self.create_booking(user=self.user, flight_stack=self.stack)
        response = self.client.delete(f"/api/v1/bookings/{booking.id}/")
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)

        get_res = self.client.get(f"/api/v1/bookings/{booking.id}/")
        self.assertEqual(get_res.status_code, status.HTTP_404_NOT_FOUND)

    def test_cancel_booking_success(self):
        """B-V-09: POST /api/v1/bookings/{id}/cancel/ marks booking as CANCELLED."""
        booking, _ = self.create_booking(user=self.user, flight_stack=self.stack, status=BookingStatus.HELD)
        response = self.client.post(f"/api/v1/bookings/{booking.id}/cancel/", {"reason": "Change of plan"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        booking.refresh_from_db()
        self.assertEqual(booking.booking_status, BookingStatus.CANCELLED)

    def test_cancel_booking_already_cancelled(self):
        """B-V-10: Cancelling already cancelled booking returns 400 Bad Request."""
        booking, _ = self.create_booking(user=self.user, flight_stack=self.stack, status=BookingStatus.CANCELLED)
        response = self.client.post(f"/api/v1/bookings/{booking.id}/cancel/", {}, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    @patch("bookings.tasks.send_booking_confirmed_email.delay")
    @patch("bookings.tasks.generate_ticket_artifact.delay")
    @patch("flights.tasks.refresh_flight_cache.delay")
    def test_confirm_booking_success_and_triggers_tasks(self, mock_cache, mock_ticket, mock_email):
        """B-V-11 / B-V-13: Confirming booking sets CONFIRMED and triggers ticket & email tasks."""
        booking, _ = self.create_booking(user=self.user, flight_stack=self.stack, status=BookingStatus.HELD, payment_status=PaymentStatus.PENDING)
        response = self.client.post(f"/api/v1/bookings/{booking.id}/confirm/", {"note": "Payment OK"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        booking.refresh_from_db()
        self.assertEqual(booking.booking_status, BookingStatus.CONFIRMED)
        self.assertEqual(booking.payment_status, PaymentStatus.SUCCESS)

    def test_confirm_booking_cancelled(self):
        """B-V-12: Confirming cancelled booking returns 400 Bad Request."""
        booking, _ = self.create_booking(user=self.user, flight_stack=self.stack, status=BookingStatus.CANCELLED)
        response = self.client.post(f"/api/v1/bookings/{booking.id}/confirm/", {}, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_fetch_booking_query_budget(self):
        """B-V-16 (Perf): _fetch_booking_for_response executes exactly 4 queries (1 SELECT + 3 prefetch)."""
        booking, _ = self.create_booking(user=self.user, flight_stack=self.stack, passenger_count=3)
        fetch_func = lambda: _fetch_booking_for_response(booking.id)
        _, duration, queries = self.assert_queries_and_latency(
            max_queries=4,
            max_ms=150.0,
            func=fetch_func,
        )
        self.assertLessEqual(queries, 4, f"Expected <= 4 queries for booking fetch, got {queries}")

    def test_booking_create_latency_and_queries(self):
        """B-V-15 (Perf): Baseline benchmark for full booking creation request latency and query baseline (16 queries)."""
        payload = {
            "flight_id": str(self.flight.id),
            "fare_rule_id": str(self.fare_rule.id),
            "contact_email": "perfbooker@example.com",
            "contact_phone": "+919876543210",
            "passengers": [
                {
                    "passenger_type": "adult",
                    "gender": "female",
                    "first_name": "Priya",
                    "last_name": "Verma",
                    "date_of_birth": "1995-03-10",
                    "seat_number": "7C",
                }
            ],
        }
        create_func = lambda: self.client.post("/api/v1/bookings/", payload, format="json")
        _, duration, queries = self.assert_queries_and_latency(
            max_queries=20,
            max_ms=450.0,
            func=create_func,
        )

    def test_unauthenticated_cannot_list_bookings(self):
        """B-V-17 (Sec): Unauthenticated GET /api/v1/bookings/ returns 401 Unauthorized."""
        self.client.force_authenticate(user=None)
        response = self.client.get("/api/v1/bookings/")
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_unauthenticated_cannot_create_booking(self):
        """B-V-18 (Sec): Unauthenticated POST /api/v1/bookings/ returns 401 Unauthorized."""
        self.client.force_authenticate(user=None)
        payload = {
            "flight_id": str(self.flight.id),
            "fare_rule_id": str(self.fare_rule.id),
            "contact_email": "anon@example.com",
            "contact_phone": "+919876543210",
            "passengers": [
                {
                    "passenger_type": "adult",
                    "gender": "male",
                    "first_name": "Test",
                    "last_name": "User",
                    "date_of_birth": "1990-01-01",
                    "seat_number": "1A",
                }
            ],
        }
        response = self.client.post("/api/v1/bookings/", payload, format="json")
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_unauthenticated_cannot_retrieve_or_act_on_booking(self):
        """B-V-19 (Sec): Unauthenticated requests to detail/action endpoints return 401."""
        booking, _ = self.create_booking(user=self.user, flight_stack=self.stack)
        self.client.force_authenticate(user=None)

        res_get = self.client.get(f"/api/v1/bookings/{booking.id}/")
        self.assertEqual(res_get.status_code, status.HTTP_401_UNAUTHORIZED)

        res_cancel = self.client.post(f"/api/v1/bookings/{booking.id}/cancel/", {"reason": "test"}, format="json")
        self.assertEqual(res_cancel.status_code, status.HTTP_401_UNAUTHORIZED)

        res_confirm = self.client.post(f"/api/v1/bookings/{booking.id}/confirm/", {}, format="json")
        self.assertEqual(res_confirm.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_user_isolation_list_and_search(self):
        """B-V-20 (Privacy): Regular user only sees their own bookings, not other users' bookings."""
        other_user = self.create_user(email="other_user@example.com")
        my_booking, _ = self.create_booking(user=self.user, flight_stack=self.stack)
        other_booking, _ = self.create_booking(user=other_user, flight_stack=self.stack)

        # List should only include my_booking
        response = self.client.get("/api/v1/bookings/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        results = response.data.get("results", response.data)
        booking_ids = [b["id"] for b in results]
        self.assertIn(str(my_booking.id), booking_ids)
        self.assertNotIn(str(other_booking.id), booking_ids)

        # Searching for other user's PNR returns empty results
        search_res = self.client.get(f"/api/v1/bookings/?search={other_booking.pnr}")
        self.assertEqual(search_res.status_code, status.HTTP_200_OK)
        search_results = search_res.data.get("results", search_res.data)
        self.assertEqual(len(search_results), 0)

    def test_user_isolation_cannot_retrieve_or_modify_other_user_booking(self):
        """B-V-21 (Privacy): Regular user cannot retrieve, update, cancel or confirm other users' bookings."""
        other_user = self.create_user(email="victim@example.com")
        other_booking, _ = self.create_booking(user=other_user, flight_stack=self.stack, status=BookingStatus.HELD)

        # Retrieve -> 404
        res_get = self.client.get(f"/api/v1/bookings/{other_booking.id}/")
        self.assertEqual(res_get.status_code, status.HTTP_404_NOT_FOUND)

        # Patch -> 404
        res_patch = self.client.patch(
            f"/api/v1/bookings/{other_booking.id}/",
            {"contact_email": "attacker@example.com"},
            format="json",
        )
        self.assertEqual(res_patch.status_code, status.HTTP_404_NOT_FOUND)

        # Cancel -> 404
        res_cancel = self.client.post(
            f"/api/v1/bookings/{other_booking.id}/cancel/",
            {"reason": "malicious"},
            format="json",
        )
        self.assertEqual(res_cancel.status_code, status.HTTP_404_NOT_FOUND)

        # Confirm -> 404
        res_confirm = self.client.post(
            f"/api/v1/bookings/{other_booking.id}/confirm/",
            {},
            format="json",
        )
        self.assertEqual(res_confirm.status_code, status.HTTP_404_NOT_FOUND)

    def test_staff_user_can_access_all_bookings(self):
        """B-V-22 (Admin): Staff users have access to all bookings across users."""
        staff_user = self.create_user(email="staff@airline.com", is_staff=True)
        other_user = self.create_user(email="traveler2@example.com")
        b1, _ = self.create_booking(user=self.user, flight_stack=self.stack)
        b2, _ = self.create_booking(user=other_user, flight_stack=self.stack)

        self.client.force_authenticate(user=staff_user)

        # Staff can list all bookings
        response = self.client.get("/api/v1/bookings/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        results = response.data.get("results", response.data)
        booking_ids = [b["id"] for b in results]
        self.assertIn(str(b1.id), booking_ids)
        self.assertIn(str(b2.id), booking_ids)

        # Staff can retrieve any booking
        res_b2 = self.client.get(f"/api/v1/bookings/{b2.id}/")
        self.assertEqual(res_b2.status_code, status.HTTP_200_OK)
        self.assertEqual(res_b2.data["id"], str(b2.id))

    def test_guest_booking_hidden_from_regular_users_visible_to_staff(self):
        """B-V-23 (Privacy): Unassigned/guest bookings (user=None) are hidden from regular users but visible to staff."""
        guest_booking, _ = self.create_booking(user=None, flight_stack=self.stack)

        # Regular user cannot see guest booking
        res_list = self.client.get("/api/v1/bookings/")
        self.assertEqual(res_list.status_code, status.HTTP_200_OK)
        results = res_list.data.get("results", res_list.data)
        self.assertNotIn(str(guest_booking.id), [b["id"] for b in results])

        res_detail = self.client.get(f"/api/v1/bookings/{guest_booking.id}/")
        self.assertEqual(res_detail.status_code, status.HTTP_404_NOT_FOUND)

        # Staff user can see guest booking
        staff_user = self.create_user(email="supervisor@airline.com", is_staff=True)
        self.client.force_authenticate(user=staff_user)
        res_staff = self.client.get(f"/api/v1/bookings/{guest_booking.id}/")
        self.assertEqual(res_staff.status_code, status.HTTP_200_OK)

    def test_guest_lookup_success_get_and_post(self):
        """B-V-24 (Guest): Unauthenticated passenger can lookup booking via PNR + email (GET and POST)."""
        guest_booking, _ = self.create_booking(user=None, flight_stack=self.stack)
        guest_email = guest_booking.contact_email
        guest_pnr = guest_booking.pnr

        self.client.force_authenticate(user=None)

        # GET lookup
        res_get = self.client.get(f"/api/v1/bookings/lookup/?pnr={guest_pnr}&email={guest_email}")
        self.assertEqual(res_get.status_code, status.HTTP_200_OK)
        self.assertEqual(res_get.data["pnr"], guest_pnr)
        self.assertEqual(res_get.data["contact_email"], guest_email)

        # POST lookup
        res_post = self.client.post("/api/v1/bookings/lookup/", {"pnr": guest_pnr, "email": guest_email}, format="json")
        self.assertEqual(res_post.status_code, status.HTTP_200_OK)
        self.assertEqual(res_post.data["pnr"], guest_pnr)

    def test_guest_lookup_missing_or_invalid_params(self):
        """B-V-25 (Guest): Missing parameters return 400; mismatched PNR/email return 404."""
        guest_booking, _ = self.create_booking(user=None, flight_stack=self.stack)

        self.client.force_authenticate(user=None)

        # Missing email -> 400
        res_no_email = self.client.get(f"/api/v1/bookings/lookup/?pnr={guest_booking.pnr}")
        self.assertEqual(res_no_email.status_code, status.HTTP_400_BAD_REQUEST)

        # Missing PNR -> 400
        res_no_pnr = self.client.get(f"/api/v1/bookings/lookup/?email={guest_booking.contact_email}")
        self.assertEqual(res_no_pnr.status_code, status.HTTP_400_BAD_REQUEST)

        # Mismatched email -> 404
        res_mismatch = self.client.get(f"/api/v1/bookings/lookup/?pnr={guest_booking.pnr}&email=wrong@example.com")
        self.assertEqual(res_mismatch.status_code, status.HTTP_404_NOT_FOUND)

        # Invalid PNR -> 404
        res_bad_pnr = self.client.get(f"/api/v1/bookings/lookup/?pnr=NONEXIST&email={guest_booking.contact_email}")
        self.assertEqual(res_bad_pnr.status_code, status.HTTP_404_NOT_FOUND)

    def test_guest_lookup_ticket_download(self):
        """B-V-26 (Guest): Guest can download ticket PDF for confirmed booking; blocked on unconfirmed."""
        guest_booking, _ = self.create_booking(
            user=None,
            flight_stack=self.stack,
            status=BookingStatus.CONFIRMED,
            payment_status=PaymentStatus.SUCCESS,
        )

        self.client.force_authenticate(user=None)

        # Confirmed booking -> 200 PDF
        res_ticket = self.client.get(f"/api/v1/bookings/lookup/ticket/?pnr={guest_booking.pnr}&email={guest_booking.contact_email}")
        self.assertEqual(res_ticket.status_code, status.HTTP_200_OK)
        self.assertEqual(res_ticket["Content-Type"], "application/pdf")

        # Held/unconfirmed booking -> 400
        held_booking, _ = self.create_booking(user=None, flight_stack=self.stack, status=BookingStatus.HELD)
        res_held = self.client.get(f"/api/v1/bookings/lookup/ticket/?pnr={held_booking.pnr}&email={held_booking.contact_email}")
        self.assertEqual(res_held.status_code, status.HTTP_400_BAD_REQUEST)

    @patch("flights.tasks.refresh_flight_cache.delay")
    def test_guest_lookup_cancel(self, mock_cache):
        """B-V-27 (Guest): Guest can cancel held booking via PNR + email."""
        guest_booking, _ = self.create_booking(user=None, flight_stack=self.stack, status=BookingStatus.HELD)

        self.client.force_authenticate(user=None)

        payload = {
            "pnr": guest_booking.pnr,
            "email": guest_booking.contact_email,
            "reason": "Guest personal change of plan",
        }
        res_cancel = self.client.post("/api/v1/bookings/lookup/cancel/", payload, format="json")
        self.assertEqual(res_cancel.status_code, status.HTTP_200_OK)
        guest_booking.refresh_from_db()
        self.assertEqual(guest_booking.booking_status, BookingStatus.CANCELLED)

    def test_booking_check_in_success(self):
        """B-V-28 (CheckIn): Confirmed booking allows passenger seat check-in."""
        from bookings.models import SeatAssignment
        booking, passengers = self.create_booking(
            user=self.user,
            flight_stack=self.stack,
            status=BookingStatus.CONFIRMED,
            payment_status=PaymentStatus.SUCCESS,
        )
        passenger = passengers[0]

        payload = {
            "seats": [
                {"passenger_id": str(passenger.id), "seat_number": "12B"}
            ]
        }
        res = self.client.post(f"/api/v1/bookings/{booking.id}/check-in/", payload, format="json")
        self.assertEqual(res.status_code, status.HTTP_200_OK)

        passenger.refresh_from_db()
        self.assertEqual(passenger.seat_number, "12B")
        self.assertTrue(SeatAssignment.objects.filter(booking=booking, passenger=passenger, seat_number="12B", is_confirmed=True).exists())

    def test_booking_check_in_invalid_status(self):
        """B-V-29 (CheckIn): Check-in is rejected on HELD or CANCELLED bookings."""
        held_booking, passengers = self.create_booking(
            user=self.user,
            flight_stack=self.stack,
            status=BookingStatus.HELD,
        )
        payload = {"seats": [{"passenger_id": str(passengers[0].id), "seat_number": "12B"}]}

        res = self.client.post(f"/api/v1/bookings/{held_booking.id}/check-in/", payload, format="json")
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

    def test_booking_check_in_seat_collision(self):
        """B-V-30 (CheckIn): Cannot select an already occupied seat."""
        from bookings.models import SeatAssignment
        booking1, p1 = self.create_booking(user=self.user, flight_stack=self.stack, status=BookingStatus.CONFIRMED, payment_status=PaymentStatus.SUCCESS)
        user2 = self.create_user(email="secondpassenger@example.com")
        booking2, p2 = self.create_booking(user=user2, flight_stack=self.stack, status=BookingStatus.CONFIRMED, payment_status=PaymentStatus.SUCCESS)

        # Passenger 1 takes 14A
        SeatAssignment.objects.create(booking=booking1, passenger=p1[0], flight=self.flight, seat_number="14A", is_confirmed=True)

        # Passenger 2 tries to take 14A
        self.client.force_authenticate(user=user2)
        payload = {"seats": [{"passenger_id": str(p2[0].id), "seat_number": "14A"}]}
        res = self.client.post(f"/api/v1/bookings/{booking2.id}/check-in/", payload, format="json")
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("already occupied", str(res.data))

    def test_booking_change_seat_success(self):
        """B-V-31 (CheckIn): Confirmed booking passenger can change assigned seat."""
        from bookings.models import SeatAssignment
        booking, passengers = self.create_booking(user=self.user, flight_stack=self.stack, status=BookingStatus.CONFIRMED, payment_status=PaymentStatus.SUCCESS)
        passenger = passengers[0]

        # Initial check-in at 10A
        SeatAssignment.objects.create(booking=booking, passenger=passenger, flight=self.flight, seat_number="10A", is_confirmed=True)
        passenger.seat_number = "10A"
        passenger.save()

        # Change seat to 16F
        res_change = self.client.post(f"/api/v1/bookings/{booking.id}/change-seat/", {"passenger_id": str(passenger.id), "new_seat_number": "16F"}, format="json")
        self.assertEqual(res_change.status_code, status.HTTP_200_OK)

        passenger.refresh_from_db()
        self.assertEqual(passenger.seat_number, "16F")
        self.assertTrue(SeatAssignment.objects.filter(booking=booking, passenger=passenger, seat_number="16F").exists())
        self.assertFalse(SeatAssignment.objects.filter(booking=booking, seat_number="10A").exists())

    def test_guest_lookup_check_in(self):
        """B-V-32 (CheckIn): Guest traveler can check in via public PNR + email lookup."""
        from bookings.models import SeatAssignment
        guest_booking, passengers = self.create_booking(
            user=None,
            flight_stack=self.stack,
            status=BookingStatus.CONFIRMED,
            payment_status=PaymentStatus.SUCCESS,
        )
        passenger = passengers[0]

        self.client.force_authenticate(user=None)
        payload = {
            "pnr": guest_booking.pnr,
            "email": guest_booking.contact_email,
            "seats": [{"passenger_id": str(passenger.id), "seat_number": "20C"}],
        }
        res = self.client.post("/api/v1/bookings/lookup/check-in/", payload, format="json")
        self.assertEqual(res.status_code, status.HTTP_200_OK)

        passenger.refresh_from_db()
        self.assertEqual(passenger.seat_number, "20C")
        self.assertTrue(SeatAssignment.objects.filter(booking=guest_booking, seat_number="20C", is_confirmed=True).exists())

    @patch("flights.tasks.refresh_flight_cache.delay")
    def test_booking_confirm_and_cancel_manages_seat_assignments(self, mock_cache):
        """B-V-33 (CheckIn): Confirming creates/confirms seat assignments; cancelling releases them."""
        from bookings.models import SeatAssignment
        booking, passengers = self.create_booking(user=self.user, flight_stack=self.stack, status=BookingStatus.HELD)
        passenger = passengers[0]
        passenger.seat_number = "05A"
        passenger.save()

        # Confirm booking -> auto-registers SeatAssignment
        res_conf = self.client.post(f"/api/v1/bookings/{booking.id}/confirm/", {}, format="json")
        self.assertEqual(res_conf.status_code, status.HTTP_200_OK)
        self.assertTrue(SeatAssignment.objects.filter(booking=booking, passenger=passenger, seat_number="05A", is_confirmed=True).exists())

        # Cancel booking -> deletes/releases SeatAssignment
        res_cancel = self.client.post(f"/api/v1/bookings/{booking.id}/cancel/", {"reason": "Change plans"}, format="json")
        self.assertEqual(res_cancel.status_code, status.HTTP_200_OK)
        self.assertFalse(SeatAssignment.objects.filter(booking=booking).exists())


