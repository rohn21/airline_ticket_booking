from rest_framework import views, status, permissions
from rest_framework.response import Response
from django.core.exceptions import ValidationError
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiResponse, extend_schema

from payments.models import Payment, PaymentStatus
from payments.serializers import (
    PaymentReadSerializer,
    PaymentCreateOrderSerializer,
    PaymentVerifySerializer,
    PaymentRefundSerializer,
    PaymentWebhookSerializer,
    PaymentWebhookResponseSerializer,
)
from payments.services import PaymentService
from bookings.models import Booking


class PaymentCreateOrderView(views.APIView):
    """
    POST /api/v1/payments/create-order/
    Initiate payment order for a HELD booking.
    """
    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(
        summary="Create Payment Order",
        description="Initiates a pending payment order for a booking in HELD status.",
        request=PaymentCreateOrderSerializer,
        responses={
            201: PaymentReadSerializer,
            400: OpenApiResponse(description="Validation error"),
            403: OpenApiResponse(description="Permission denied"),
        },
        tags=["Payments"],
    )
    def post(self, request):
        serializer = PaymentCreateOrderSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        booking = get_object_or_404(
            Booking,
            id=serializer.validated_data["booking_id"],
            is_deleted=False,
        )

        # Scoping: non-staff can only initiate payment for their own booking
        if not request.user.is_staff and booking.user and booking.user != request.user:
            return Response(
                {"detail": "You do not have permission to pay for this booking."},
                status=status.HTTP_403_FORBIDDEN,
            )

        try:
            payment = PaymentService.create_payment_order(
                booking=booking,
                provider=serializer.validated_data.get("provider", "mock"),
                user=request.user,
                metadata=serializer.validated_data.get("metadata", {}),
            )
        except ValidationError as e:
            return Response({"detail": str(e)}, status=status.HTTP_400_BAD_REQUEST)

        return Response(
            PaymentReadSerializer(payment).data,
            status=status.HTTP_201_CREATED,
        )


class PaymentVerifyView(views.APIView):
    """
    POST /api/v1/payments/verify/
    Verify and capture payment for an order, confirming the booking.
    """
    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(
        summary="Verify & Capture Payment",
        description="Verifies gateway payment capture, confirms the booking, and triggers ticket issuance.",
        request=PaymentVerifySerializer,
        responses={
            200: PaymentReadSerializer,
            400: OpenApiResponse(description="Invalid order or capture error"),
        },
        tags=["Payments"],
    )
    def post(self, request):
        serializer = PaymentVerifySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        order_id = serializer.validated_data["order_id"]
        transaction_id = serializer.validated_data.get("transaction_id")
        payment_method = serializer.validated_data.get("payment_method", "card")
        metadata = serializer.validated_data.get("metadata", {})

        try:
            payment = PaymentService.verify_and_capture_payment(
                order_id=order_id,
                transaction_id=transaction_id,
                payment_method=payment_method,
                metadata=metadata,
            )
        except ValidationError as e:
            return Response({"detail": str(e)}, status=status.HTTP_400_BAD_REQUEST)

        return Response(
            PaymentReadSerializer(payment).data,
            status=status.HTTP_200_OK,
        )


class PaymentWebhookView(views.APIView):
    """
    POST /api/v1/payments/webhook/
    Webhook endpoint for asynchronous gateway event notifications.
    """
    permission_classes = [permissions.AllowAny]
    authentication_classes = []

    @extend_schema(
        summary="Payment Gateway Webhook",
        description="Processes asynchronous payment gateway callbacks (capture/failure events).",
        request=PaymentWebhookSerializer,
        responses={
            200: PaymentWebhookResponseSerializer,
            400: OpenApiResponse(description="Missing order_id or invalid event payload"),
        },
        tags=["Payments"],
    )
    def post(self, request):
        data = request.data
        event = data.get("event", "payment.captured")
        order_id = data.get("order_id") or data.get("data", {}).get("order_id")

        if not order_id:
            return Response(
                {"detail": "Missing order_id in webhook payload."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if event in ["payment.captured", "payment.succeeded", "charge.success"]:
            transaction_id = data.get("transaction_id") or data.get("data", {}).get("id")
            try:
                PaymentService.verify_and_capture_payment(
                    order_id=order_id,
                    transaction_id=transaction_id,
                    metadata={"webhook_event": event},
                )
            except ValidationError as e:
                return Response({"detail": str(e)}, status=status.HTTP_400_BAD_REQUEST)
        elif event in ["payment.failed", "charge.failed"]:
            error_message = data.get("error_message", "Payment failed via webhook")
            PaymentService.record_payment_failure(order_id=order_id, error_message=error_message)

        return Response({"status": "processed"}, status=status.HTTP_200_OK)


class PaymentDetailView(views.APIView):
    """
    GET /api/v1/payments/<uuid:pk>/
    Retrieve payment details.
    """
    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(
        summary="Retrieve Payment Detail",
        description="Returns payment details for the owning user or staff.",
        responses={
            200: PaymentReadSerializer,
            403: OpenApiResponse(description="Permission denied"),
            404: OpenApiResponse(description="Payment not found"),
        },
        tags=["Payments"],
    )
    def get(self, request, pk):
        payment = get_object_or_404(Payment, id=pk, is_deleted=False)
        if not request.user.is_staff and payment.user != request.user:
            return Response({"detail": "Permission denied."}, status=status.HTTP_403_FORBIDDEN)

        return Response(PaymentReadSerializer(payment).data, status=status.HTTP_200_OK)
