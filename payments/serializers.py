from decimal import Decimal
from rest_framework import serializers

from payments.models import Payment, PaymentProvider, PaymentStatus
from bookings.models import Booking, BookingStatus


class PaymentReadSerializer(serializers.ModelSerializer):
    booking_pnr = serializers.CharField(source="booking.pnr", read_only=True)

    class Meta:
        model = Payment
        fields = (
            "id",
            "booking",
            "booking_pnr",
            "user",
            "provider",
            "amount",
            "currency",
            "status",
            "order_id",
            "transaction_id",
            "payment_method",
            "error_message",
            "refunded_amount",
            "metadata",
            "created_at",
            "updated_at",
        )
        read_only_fields = fields


class PaymentCreateOrderSerializer(serializers.Serializer):
    booking_id = serializers.UUIDField(required=True)
    provider = serializers.ChoiceField(
        choices=PaymentProvider.choices,
        default=PaymentProvider.MOCK,
    )
    metadata = serializers.DictField(required=False, default=dict)

    def validate_booking_id(self, value):
        try:
            booking = Booking.objects.get(id=value, is_deleted=False)
        except Booking.DoesNotExist:
            raise serializers.ValidationError("Booking does not exist.")

        if booking.booking_status != BookingStatus.HELD:
            raise serializers.ValidationError(
                f"Booking must be in 'held' status to initiate payment. Current status: '{booking.booking_status}'."
            )

        if booking.payment_status == PaymentStatus.SUCCESS:
            raise serializers.ValidationError("Booking has already been paid.")

        return value


class PaymentVerifySerializer(serializers.Serializer):
    order_id = serializers.CharField(required=True)
    transaction_id = serializers.CharField(required=False, allow_blank=True)
    payment_method = serializers.CharField(required=False, default="card")
    signature = serializers.CharField(required=False, allow_blank=True)
    metadata = serializers.DictField(required=False, default=dict)


class PaymentRefundSerializer(serializers.Serializer):
    reason = serializers.CharField(required=False, default="Customer cancellation")


class PaymentWebhookSerializer(serializers.Serializer):
    event = serializers.CharField(required=False, default="payment.captured")
    order_id = serializers.CharField(required=False, allow_blank=True)
    transaction_id = serializers.CharField(required=False, allow_blank=True)
    error_message = serializers.CharField(required=False, allow_blank=True)
    data = serializers.DictField(required=False, default=dict)


class PaymentWebhookResponseSerializer(serializers.Serializer):
    status = serializers.CharField()
