import os
from django.conf import settings
from django.http import HttpResponse
from rest_framework import views, permissions, status, serializers
from rest_framework.response import Response
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiResponse, extend_schema
from bookings.models import Booking
from tickets.services.ticket_service import TicketService
from tickets.services.qr_service import QRService


class TicketDownloadView(views.APIView):
    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(
        summary="Download E-Ticket PDF",
        description="Streams the boarding pass / e-ticket PDF for the given PNR.",
        responses={
            200: OpenApiResponse(response=OpenApiTypes.BINARY, description="PDF binary file"),
            403: OpenApiResponse(description="Permission denied"),
            404: OpenApiResponse(description="Booking not found"),
        },
        tags=["Tickets"],
    )
    def get(self, request, pnr):
        try:
            booking = Booking.objects.select_related(
                "flight",
                "flight__airline",
                "flight__route__origin",
                "flight__route__destination",
                "fare_rule__fare_class",
            ).prefetch_related("passengers").get(pnr__iexact=pnr, is_deleted=False)
        except Booking.DoesNotExist:
            return Response({"detail": "Booking not found."}, status=status.HTTP_404_NOT_FOUND)

        if not request.user.is_staff and booking.user != request.user:
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)

        full_path = TicketService.get_ticket_file_path(booking.pnr)

        # Check if pre-generated ticket already exists on disk
        if not (booking.ticket_url and os.path.exists(full_path)):
            try:
                TicketService.generate_and_save(str(booking.id))
                full_path = TicketService.get_ticket_file_path(booking.pnr)
            except Exception as e:
                return Response({"detail": f"Failed to generate ticket: {str(e)}"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

        if os.path.exists(full_path):
            with open(full_path, "rb") as f:
                pdf_bytes = f.read()
        else:
            try:
                pdf_bytes = TicketService.generate_pdf_bytes(booking)
            except Exception as e:
                return Response({"detail": f"Ticket file not found: {str(e)}"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

        response = HttpResponse(pdf_bytes, content_type="application/pdf")
        response["Content-Disposition"] = f'attachment; filename="ticket_{booking.pnr}.pdf"'
        return response


class TicketQRView(views.APIView):
    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(
        summary="Download Boarding QR Code",
        description="Returns a PNG QR code image encoding the booking PNR.",
        responses={
            200: OpenApiResponse(response=OpenApiTypes.BINARY, description="PNG image"),
            403: OpenApiResponse(description="Permission denied"),
            404: OpenApiResponse(description="Booking not found"),
        },
        tags=["Tickets"],
    )
    def get(self, request, pnr):
        try:
            booking = Booking.objects.select_related(
                "flight",
                "flight__airline",
                "flight__route__origin",
                "flight__route__destination",
                "fare_rule__fare_class",
            ).prefetch_related("passengers").get(pnr__iexact=pnr, is_deleted=False)
        except Booking.DoesNotExist:
            return Response({"detail": "Booking not found."}, status=status.HTTP_404_NOT_FOUND)

        if not request.user.is_staff and booking.user != request.user:
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)

        qr_payload = QRService.build_boarding_pass_payload(booking)
        qr_bytes = QRService.generate_qr_bytes(qr_payload)
        response = HttpResponse(qr_bytes, content_type="image/png")
        response["Content-Disposition"] = f'inline; filename="qr_{booking.pnr}.png"'
        return response


class TicketVerifyAirportSerializer(serializers.Serializer):
    code = serializers.CharField()
    city = serializers.CharField()


class TicketVerifyPassengerSerializer(serializers.Serializer):
    name = serializers.CharField()
    seat_number = serializers.CharField()
    passenger_type = serializers.CharField()


class TicketVerifyResponseSerializer(serializers.Serializer):
    verified = serializers.BooleanField()
    pnr = serializers.CharField()
    booking_status = serializers.CharField()
    payment_status = serializers.CharField()
    airline = serializers.CharField()
    flight_number = serializers.CharField()
    origin = TicketVerifyAirportSerializer()
    destination = TicketVerifyAirportSerializer()
    departure_time = serializers.DateTimeField()
    arrival_time = serializers.DateTimeField()
    gate = serializers.CharField()
    terminal = serializers.CharField()
    fare_class = serializers.CharField()
    passengers = TicketVerifyPassengerSerializer(many=True)


class TicketVerifyView(views.APIView):
    permission_classes = [permissions.AllowAny]
    authentication_classes = []

    @extend_schema(
        summary="Verify Boarding Pass by PNR",
        description="Public read-only boarding pass verification payload for QR code scans.",
        responses={
            200: OpenApiResponse(response=TicketVerifyResponseSerializer, description="Verified boarding pass details"),
            404: OpenApiResponse(description="Booking not found"),
        },
        tags=["Tickets"],
    )
    def get(self, request, pnr):
        try:
            booking = Booking.objects.select_related(
                "flight",
                "flight__airline",
                "flight__route__origin",
                "flight__route__destination",
                "fare_rule__fare_class",
            ).prefetch_related("passengers").get(pnr__iexact=pnr, is_deleted=False)
        except Booking.DoesNotExist:
            return Response({"detail": "Boarding pass not found."}, status=status.HTTP_404_NOT_FOUND)

        is_valid = booking.booking_status in ("confirmed", "ticketed")
        passengers = [
            {
                "name": f"{p.first_name} {p.last_name}".strip(),
                "seat_number": p.seat_number or "Auto",
                "passenger_type": p.get_passenger_type_display(),
            }
            for p in booking.passengers.all()
        ]

        return Response(
            {
                "verified": is_valid,
                "pnr": booking.pnr,
                "booking_status": booking.booking_status,
                "payment_status": booking.payment_status,
                "airline": booking.flight.airline.name if booking.flight.airline else "AeroWay",
                "flight_number": booking.flight.flight_number,
                "origin": {
                    "code": booking.flight.route.origin.code,
                    "city": booking.flight.route.origin.city,
                },
                "destination": {
                    "code": booking.flight.route.destination.code,
                    "city": booking.flight.route.destination.city,
                },
                "departure_time": booking.flight.departure_time,
                "arrival_time": booking.flight.arrival_time,
                "gate": booking.flight.gate or "TBD",
                "terminal": booking.flight.terminal or "TBD",
                "fare_class": booking.fare_rule.fare_class.name if booking.fare_rule else "Standard",
                "passengers": passengers,
            },
            status=status.HTTP_200_OK,
        )
