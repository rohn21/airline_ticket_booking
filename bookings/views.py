from django.db import transaction
from rest_framework import status, permissions, viewsets, filters
from rest_framework.decorators import action
from rest_framework.response import Response

from bookings.models import Booking
from bookings.serializers import (
    BookingCreateSerializer,
    BookingReadSerializer,
    BookingContactUpdateSerializer,
    BookingCancelSerializer,
    BookingConfirmSerializer,
)
from bookings.tasks import (
    send_booking_created_email,
    send_booking_confirmed_email,
    generate_ticket_artifact,
)
from flights.tasks import refresh_flight_cache
from notifications.services.realtime_service import RealtimeService


def _fetch_booking_for_response(booking_id):
    """
    Re-fetch the booking with a single optimised query covering all nested
    relations required by BookingReadSerializer.  This collapses the
    ~8-10 lazy SELECT statements that would otherwise fire during
    serialisation into 4 queries (1 SELECT + 3 prefetch JOINs).
    """
    return (
        Booking.objects
        .select_related(
            "user",
            "flight",
            "flight__route__origin",
            "flight__route__destination",
            "flight__airline",
            "flight__aircraft",
            "fare_rule",
        )
        .prefetch_related(
            "passengers",
            "seat_assignments",
            "audits",
        )
        .get(id=booking_id)
    )


class BookingViewSet(viewsets.ModelViewSet):
    permission_classes = [permissions.IsAuthenticated]
    filter_backends = [filters.SearchFilter]
    search_fields = [
        "pnr",
        "contact_email",
        "contact_phone",
        "flight__flight_number",
        "flight__route__origin__code",
        "flight__route__destination__code",
    ]

    serializer_class = BookingReadSerializer

    def get_queryset(self):
        user = getattr(self.request, "user", None)
        if not user or not user.is_authenticated:
            return Booking.objects.none()

        qs = (
            Booking.objects
            .filter(is_deleted=False)
            .select_related(
                "user",
                "flight",
                "flight__route__origin",
                "flight__route__destination",
                "flight__airline",
                "flight__aircraft",
                "fare_rule",
            )
            .prefetch_related("passengers", "seat_assignments", "audits")
        )
        if user.is_staff:
            return qs
        return qs.filter(user=user)

    def get_serializer_class(self):
        if self.action == "create":
            return BookingCreateSerializer
        if self.action in ["partial_update", "update"]:
            return BookingContactUpdateSerializer
        if self.action == "cancel":
            return BookingCancelSerializer
        if self.action == "confirm":
            return BookingConfirmSerializer
        return BookingReadSerializer

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        with transaction.atomic():
            booking = serializer.save()

            transaction.on_commit(
                lambda booking_id=booking.id: send_booking_created_email.delay(booking_id)
            )
            transaction.on_commit(
                lambda flight_id=booking.flight_id: refresh_flight_cache.delay(flight_id)
            )

        # Re-fetch with all relations pre-loaded — eliminates N+1 on serialisation
        booking = _fetch_booking_for_response(booking.id)
        RealtimeService.push_booking_event(booking, "booking_created")
        RealtimeService.push_flight_update(booking.flight, event_name="seats_allocated")
        return Response(
            BookingReadSerializer(booking, context=self.get_serializer_context()).data,
            status=status.HTTP_201_CREATED,
        )

    def update(self, request, *args, **kwargs):
        kwargs["partial"] = True
        return self.partial_update(request, *args, **kwargs)

    def partial_update(self, request, *args, **kwargs):
        booking = self.get_object()
        serializer = self.get_serializer(booking, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)

        with transaction.atomic():
            booking = serializer.save()

        return Response(
            BookingReadSerializer(booking, context=self.get_serializer_context()).data,
            status=status.HTTP_200_OK,
        )

    @action(detail=True, methods=["post"], url_path="cancel")
    def cancel(self, request, pk=None):
        booking = self.get_object()
        serializer = self.get_serializer(booking, data=request.data)
        serializer.is_valid(raise_exception=True)

        with transaction.atomic():
            booking = serializer.save()

            transaction.on_commit(
                lambda flight_id=booking.flight_id: refresh_flight_cache.delay(flight_id)
            )
            transaction.on_commit(
                lambda b=booking: (
                    RealtimeService.push_booking_event(b, "booking_cancelled"),
                    RealtimeService.push_flight_update(b.flight, event_name="seats_released"),
                    RealtimeService.push_seat_map_update(b.flight, event_name="seats_released"),
                )
            )

        return Response(
            BookingReadSerializer(booking, context=self.get_serializer_context()).data,
            status=status.HTTP_200_OK,
        )

    @action(detail=True, methods=["post"], url_path="confirm")
    def confirm(self, request, pk=None):
        booking = self.get_object()
        serializer = self.get_serializer(booking, data=request.data)
        serializer.is_valid(raise_exception=True)

        with transaction.atomic():
            booking = serializer.save()

            transaction.on_commit(
                lambda booking_id=booking.id: send_booking_confirmed_email.delay(booking_id)
            )
            transaction.on_commit(
                lambda booking_id=booking.id: generate_ticket_artifact.delay(booking_id)
            )
            transaction.on_commit(
                lambda flight_id=booking.flight_id: refresh_flight_cache.delay(flight_id)
            )
            transaction.on_commit(
                lambda b=booking: (
                    RealtimeService.push_booking_event(b, "booking_confirmed"),
                    RealtimeService.push_flight_update(b.flight, event_name="booking_confirmed"),
                )
            )

        return Response(
            BookingReadSerializer(booking, context=self.get_serializer_context()).data,
            status=status.HTTP_200_OK,
        )

    @action(detail=False, methods=["get", "post"], url_path="lookup", permission_classes=[permissions.AllowAny])
    def lookup(self, request):
        """
        Public endpoint for guest and authenticated travelers to lookup a booking
        using their unique PNR and contact email without requiring account login.
        """
        if request.method == "POST":
            pnr = request.data.get("pnr")
            email = request.data.get("email") or request.data.get("contact_email")
        else:
            pnr = request.query_params.get("pnr")
            email = request.query_params.get("email") or request.query_params.get("contact_email")

        if not pnr or not email:
            return Response(
                {"detail": "Both PNR and email are required for booking lookup."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        booking = (
            Booking.objects
            .filter(is_deleted=False, pnr__iexact=str(pnr).strip(), contact_email__iexact=str(email).strip())
            .select_related(
                "user",
                "flight",
                "flight__route__origin",
                "flight__route__destination",
                "flight__airline",
                "flight__aircraft",
                "fare_rule",
            )
            .prefetch_related("passengers", "seat_assignments", "audits")
            .first()
        )

        if not booking:
            return Response(
                {"detail": "No booking found matching the provided PNR and email."},
                status=status.HTTP_404_NOT_FOUND,
            )

        return Response(
            BookingReadSerializer(booking, context=self.get_serializer_context()).data,
            status=status.HTTP_200_OK,
        )

    @action(detail=False, methods=["get"], url_path="lookup/ticket", permission_classes=[permissions.AllowAny])
    def lookup_ticket(self, request):
        """
        Public endpoint for guest passengers to download their ticket PDF
        by providing matching PNR and contact email.
        """
        import os
        from django.conf import settings
        from django.http import HttpResponse
        from bookings.models import BookingStatus
        from tickets.services.ticket_service import TicketService

        pnr = request.query_params.get("pnr")
        email = request.query_params.get("email") or request.query_params.get("contact_email")

        if not pnr or not email:
            return Response(
                {"detail": "Both PNR and email are required to download ticket."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        booking = Booking.objects.filter(
            is_deleted=False,
            pnr__iexact=str(pnr).strip(),
            contact_email__iexact=str(email).strip(),
        ).first()

        if not booking:
            return Response(
                {"detail": "No booking found matching the provided PNR and email."},
                status=status.HTTP_404_NOT_FOUND,
            )

        if booking.booking_status not in [BookingStatus.CONFIRMED, BookingStatus.TICKETED]:
            return Response(
                {"detail": f"Ticket is only available for confirmed or ticketed bookings (current status: {booking.booking_status})."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        relative_path = f"tickets/ticket_{booking.pnr}.pdf"
        full_path = os.path.join(settings.MEDIA_ROOT, relative_path)

        if not (booking.ticket_url and os.path.exists(full_path)):
            try:
                TicketService.generate_and_save(str(booking.id))
                booking.refresh_from_db(fields=["ticket_url"])
                full_path = os.path.join(settings.MEDIA_ROOT, booking.ticket_url.lstrip("/media/"))
            except Exception as e:
                return Response(
                    {"detail": f"Failed to generate ticket: {str(e)}"},
                    status=status.HTTP_500_INTERNAL_SERVER_ERROR,
                )

        if os.path.exists(full_path):
            with open(full_path, "rb") as f:
                pdf_bytes = f.read()
        else:
            return Response(
                {"detail": "Ticket file not found."},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

        response = HttpResponse(pdf_bytes, content_type="application/pdf")
        response["Content-Disposition"] = f'attachment; filename="ticket_{booking.pnr}.pdf"'
        return response

    @action(detail=False, methods=["post"], url_path="lookup/cancel", permission_classes=[permissions.AllowAny])
    def lookup_cancel(self, request):
        """
        Public endpoint for guest passengers to cancel their booking
        by providing matching PNR and contact email.
        """
        pnr = request.data.get("pnr")
        email = request.data.get("email") or request.data.get("contact_email")
        reason = request.data.get("reason", "Cancelled by guest")

        if not pnr or not email:
            return Response(
                {"detail": "Both PNR and email are required to cancel booking."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        booking = Booking.objects.filter(
            is_deleted=False,
            pnr__iexact=str(pnr).strip(),
            contact_email__iexact=str(email).strip(),
        ).first()

        if not booking:
            return Response(
                {"detail": "No booking found matching the provided PNR and email."},
                status=status.HTTP_404_NOT_FOUND,
            )

        serializer = BookingCancelSerializer(booking, data={"reason": reason}, context=self.get_serializer_context())
        serializer.is_valid(raise_exception=True)

        with transaction.atomic():
            booking = serializer.save()
            transaction.on_commit(
                lambda flight_id=booking.flight_id: refresh_flight_cache.delay(flight_id)
            )
            transaction.on_commit(
                lambda b=booking: (
                    RealtimeService.push_booking_event(b, "booking_cancelled"),
                    RealtimeService.push_flight_update(b.flight, event_name="seats_released"),
                    RealtimeService.push_seat_map_update(b.flight, event_name="seats_released"),
                )
            )

        return Response(
            BookingReadSerializer(booking, context=self.get_serializer_context()).data,
            status=status.HTTP_200_OK,
        )

    @action(detail=True, methods=["post"], url_path="check-in")
    def check_in(self, request, pk=None):
        """
        Check in passengers on a confirmed/ticketed booking and assign designated seats.
        Payload:
        {
            "seats": [
                {"passenger_id": "<uuid>", "seat_number": "12A"}
            ]
        }
        """
        from bookings.models import BookingStatus, SeatAssignment, BookingAudit

        booking = self.get_object()

        if booking.booking_status not in [BookingStatus.CONFIRMED, BookingStatus.TICKETED]:
            return Response(
                {"detail": f"Check-in is only available for confirmed or ticketed bookings (current status: {booking.booking_status})."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        seats_data = request.data.get("seats")
        if not seats_data or not isinstance(seats_data, list):
            return Response(
                {"detail": "A non-empty list of seat assignments ('seats') is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        booking_passengers = {str(p.id): p for p in booking.passengers.all()}
        assigned_seats = []

        with transaction.atomic():
            for item in seats_data:
                p_id = str(item.get("passenger_id", "")).strip()
                seat_num = str(item.get("seat_number", "")).strip().upper()

                if not p_id or not seat_num:
                    return Response(
                        {"detail": "Each item must specify 'passenger_id' and 'seat_number'."},
                        status=status.HTTP_400_BAD_REQUEST,
                    )

                if p_id not in booking_passengers:
                    return Response(
                        {"detail": f"Passenger {p_id} does not belong to this booking."},
                        status=status.HTTP_400_BAD_REQUEST,
                    )

                passenger = booking_passengers[p_id]

                collision = (
                    SeatAssignment.objects
                    .select_for_update()
                    .filter(flight=booking.flight, seat_number=seat_num, is_confirmed=True)
                    .exclude(passenger=passenger)
                    .first()
                )
                if collision:
                    return Response(
                        {"detail": f"Seat {seat_num} is already occupied on this flight."},
                        status=status.HTTP_400_BAD_REQUEST,
                    )

                SeatAssignment.objects.update_or_create(
                    passenger=passenger,
                    flight=booking.flight,
                    defaults={
                        "booking": booking,
                        "seat_number": seat_num,
                        "is_confirmed": True,
                    },
                )

                passenger.seat_number = seat_num
                passenger.save(update_fields=["seat_number", "updated_at"])
                assigned_seats.append(f"{passenger.first_name} {passenger.last_name}: {seat_num}")

            actor = request.user if request.user.is_authenticated else None
            BookingAudit.objects.create(
                booking=booking,
                action="check_in_completed",
                note=f"Checked in passenger(s): {', '.join(assigned_seats)}",
                metadata={"assigned_seats": assigned_seats},
                actor=actor,
            )

        updated_booking = _fetch_booking_for_response(booking.id)
        seat_numbers = [item.get("seat_number", "").strip().upper() for item in seats_data]
        RealtimeService.push_booking_event(
            updated_booking,
            "check_in_completed",
            extra={"assigned_seats": assigned_seats},
        )
        RealtimeService.push_seat_map_update(
            updated_booking.flight,
            seats_changed=seat_numbers,
            event_name="check_in_completed",
        )
        return Response(
            BookingReadSerializer(updated_booking, context=self.get_serializer_context()).data,
            status=status.HTTP_200_OK,
        )

    @action(detail=True, methods=["post"], url_path="change-seat")
    def change_seat(self, request, pk=None):
        """
        Post-booking / post-check-in seat change for a specific passenger.
        Payload:
        {
            "passenger_id": "<uuid>",
            "new_seat_number": "14B"
        }
        """
        from bookings.models import BookingStatus, SeatAssignment, BookingAudit

        booking = self.get_object()

        if booking.booking_status not in [BookingStatus.CONFIRMED, BookingStatus.TICKETED]:
            return Response(
                {"detail": f"Seat changes are only allowed for confirmed or ticketed bookings (current status: {booking.booking_status})."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        p_id = str(request.data.get("passenger_id", "")).strip()
        new_seat = str(request.data.get("new_seat_number", "")).strip().upper()

        if not p_id or not new_seat:
            return Response(
                {"detail": "Both 'passenger_id' and 'new_seat_number' are required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        passenger = booking.passengers.filter(id=p_id).first()
        if not passenger:
            return Response(
                {"detail": f"Passenger {p_id} does not belong to this booking."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        with transaction.atomic():
            collision = (
                SeatAssignment.objects
                .select_for_update()
                .filter(flight=booking.flight, seat_number=new_seat, is_confirmed=True)
                .exclude(passenger=passenger)
                .first()
            )
            if collision:
                return Response(
                    {"detail": f"Seat {new_seat} is already occupied on this flight."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            prev_seat = passenger.seat_number
            SeatAssignment.objects.update_or_create(
                passenger=passenger,
                flight=booking.flight,
                defaults={
                    "booking": booking,
                    "seat_number": new_seat,
                    "is_confirmed": True,
                },
            )

            passenger.seat_number = new_seat
            passenger.save(update_fields=["seat_number", "updated_at"])

            actor = request.user if request.user.is_authenticated else None
            BookingAudit.objects.create(
                booking=booking,
                action="seat_changed",
                note=f"Passenger {passenger.first_name} {passenger.last_name} seat changed from {prev_seat or 'unassigned'} to {new_seat}",
                metadata={"passenger_id": str(passenger.id), "previous_seat": prev_seat, "new_seat": new_seat},
                actor=actor,
            )

        updated_booking = _fetch_booking_for_response(booking.id)
        RealtimeService.push_booking_event(
            updated_booking,
            "seat_changed",
            extra={"new_seat": new_seat},
        )
        RealtimeService.push_seat_map_update(
            updated_booking.flight,
            seats_changed=[new_seat],
            event_name="seat_changed",
        )
        return Response(
            BookingReadSerializer(updated_booking, context=self.get_serializer_context()).data,
            status=status.HTTP_200_OK,
        )

    @action(detail=False, methods=["post"], url_path="lookup/check-in", permission_classes=[permissions.AllowAny])
    def lookup_check_in(self, request):
        """
        Public endpoint for guest travelers to check in and select seats via PNR and contact email.
        Payload:
        {
            "pnr": "ABC123",
            "email": "guest@example.com",
            "seats": [
                {"passenger_id": "<uuid>", "seat_number": "12A"}
            ]
        }
        """
        from bookings.models import BookingStatus, SeatAssignment, BookingAudit

        pnr = request.data.get("pnr")
        email = request.data.get("email") or request.data.get("contact_email")
        seats_data = request.data.get("seats")

        if not pnr or not email:
            return Response(
                {"detail": "Both PNR and email are required for guest check-in."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if not seats_data or not isinstance(seats_data, list):
            return Response(
                {"detail": "A non-empty list of seat assignments ('seats') is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        booking = Booking.objects.filter(
            is_deleted=False,
            pnr__iexact=str(pnr).strip(),
            contact_email__iexact=str(email).strip(),
        ).first()

        if not booking:
            return Response(
                {"detail": "No booking found matching the provided PNR and email."},
                status=status.HTTP_404_NOT_FOUND,
            )

        if booking.booking_status not in [BookingStatus.CONFIRMED, BookingStatus.TICKETED]:
            return Response(
                {"detail": f"Check-in is only available for confirmed or ticketed bookings (current status: {booking.booking_status})."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        booking_passengers = {str(p.id): p for p in booking.passengers.all()}
        assigned_seats = []

        with transaction.atomic():
            for item in seats_data:
                p_id = str(item.get("passenger_id", "")).strip()
                seat_num = str(item.get("seat_number", "")).strip().upper()

                if not p_id or not seat_num:
                    return Response(
                        {"detail": "Each item must specify 'passenger_id' and 'seat_number'."},
                        status=status.HTTP_400_BAD_REQUEST,
                    )

                if p_id not in booking_passengers:
                    return Response(
                        {"detail": f"Passenger {p_id} does not belong to this booking."},
                        status=status.HTTP_400_BAD_REQUEST,
                    )

                passenger = booking_passengers[p_id]

                collision = (
                    SeatAssignment.objects
                    .select_for_update()
                    .filter(flight=booking.flight, seat_number=seat_num, is_confirmed=True)
                    .exclude(passenger=passenger)
                    .first()
                )
                if collision:
                    return Response(
                        {"detail": f"Seat {seat_num} is already occupied on this flight."},
                        status=status.HTTP_400_BAD_REQUEST,
                    )

                SeatAssignment.objects.update_or_create(
                    passenger=passenger,
                    flight=booking.flight,
                    defaults={
                        "booking": booking,
                        "seat_number": seat_num,
                        "is_confirmed": True,
                    },
                )

                passenger.seat_number = seat_num
                passenger.save(update_fields=["seat_number", "updated_at"])
                assigned_seats.append(f"{passenger.first_name} {passenger.last_name}: {seat_num}")

            BookingAudit.objects.create(
                booking=booking,
                action="guest_check_in_completed",
                note=f"Guest checked in passenger(s): {', '.join(assigned_seats)}",
                metadata={"assigned_seats": assigned_seats, "pnr": booking.pnr},
                actor=None,
            )

        updated_booking = _fetch_booking_for_response(booking.id)
        seat_numbers = [item.get("seat_number", "").strip().upper() for item in seats_data]
        RealtimeService.push_booking_event(
            updated_booking,
            "guest_check_in_completed",
            extra={"assigned_seats": assigned_seats},
        )
        RealtimeService.push_seat_map_update(
            updated_booking.flight,
            seats_changed=seat_numbers,
            event_name="guest_check_in_completed",
        )
        return Response(
            BookingReadSerializer(updated_booking, context=self.get_serializer_context()).data,
            status=status.HTTP_200_OK,
        )