import os
from django.conf import settings
from django.http import HttpResponse
from rest_framework import views, permissions, status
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

        relative_path = f"tickets/ticket_{booking.pnr}.pdf"
        full_path = os.path.join(settings.MEDIA_ROOT, relative_path)

        # Check if pre-generated ticket already exists on disk
        if not (booking.ticket_url and os.path.exists(full_path)):
            try:
                TicketService.generate_and_save(str(booking.id))
            except Exception as e:
                return Response({"detail": f"Failed to generate ticket: {str(e)}"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

        if os.path.exists(full_path):
            with open(full_path, "rb") as f:
                pdf_bytes = f.read()
        else:
            return Response({"detail": "Ticket file not found."}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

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
            booking = Booking.objects.get(pnr__iexact=pnr, is_deleted=False)
        except Booking.DoesNotExist:
            return Response({"detail": "Booking not found."}, status=status.HTTP_404_NOT_FOUND)

        if not request.user.is_staff and booking.user != request.user:
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)

        qr_bytes = QRService.generate_qr_bytes(booking.pnr)
        response = HttpResponse(qr_bytes, content_type="image/png")
        response["Content-Disposition"] = f'inline; filename="qr_{booking.pnr}.png"'
        return response
