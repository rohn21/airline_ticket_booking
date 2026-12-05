import uuid
from decimal import Decimal
from typing import Optional, Dict, Any

from django.db import transaction
from django.utils import timezone
from django.core.exceptions import ValidationError

from payments.models import Payment, PaymentStatus, PaymentProvider
from bookings.models import Booking, BookingStatus, BookingAudit
from bookings.tasks import send_booking_confirmed_email, generate_ticket_artifact
from flights.tasks import refresh_flight_cache
from notifications.services.realtime_service import RealtimeService


class PaymentService:
    """
    Business service handling payment initiation, verification, capture, and refunds.
    """

    @classmethod
    @transaction.atomic
    def create_payment_order(
        cls,
        booking: Booking,
        provider: str = PaymentProvider.MOCK,
        user=None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Payment:
        """
        Creates a pending payment order for a HELD booking.
        """
        if booking.booking_status != BookingStatus.HELD:
            raise ValidationError("Payment orders can only be created for bookings in HELD status.")

        if booking.expires_at and booking.expires_at <= timezone.now():
            raise ValidationError("This booking has expired. Please create a new booking.")

        if booking.payment_status == PaymentStatus.SUCCESS:
            raise ValidationError("This booking has already been paid for.")

        assigned_user = user or booking.user
        order_id = f"order_{provider}_{uuid.uuid4().hex[:16]}"

        payment = Payment.objects.create(
            booking=booking,
            user=assigned_user,
            provider=provider,
            amount=booking.total_amount,
            currency=booking.currency,
            status=PaymentStatus.PENDING,
            order_id=order_id,
            metadata=metadata or {},
        )

        BookingAudit.objects.create(
            booking=booking,
            action="payment_initiated",
            note=f"Payment order {order_id} initiated via {provider}.",
            metadata={"payment_id": str(payment.id), "amount": str(payment.amount), "provider": provider},
            actor_id=assigned_user.id if assigned_user else None,
        )

        return payment

    @classmethod
    @transaction.atomic
    def verify_and_capture_payment(
        cls,
        order_id: str,
        transaction_id: Optional[str] = None,
        payment_method: str = "card",
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Payment:
        """
        Verifies payment capture from gateway, locks in booking confirmation,
        and triggers async ticket issuance and email dispatch.
        """
        try:
            payment = Payment.objects.select_for_update().get(order_id=order_id)
        except Payment.DoesNotExist:
            raise ValidationError(f"Payment with order_id '{order_id}' does not exist.")

        # Idempotency check: if already success, return immediately
        if payment.status == PaymentStatus.SUCCESS:
            return payment

        booking = Booking.objects.select_for_update().get(id=payment.booking_id)

        txn_id = transaction_id or f"txn_{uuid.uuid4().hex[:16]}"
        payment.status = PaymentStatus.SUCCESS
        payment.transaction_id = txn_id
        payment.payment_method = payment_method
        if metadata:
            payment.metadata.update(metadata)
        payment.save(update_fields=["status", "transaction_id", "payment_method", "metadata", "updated_at"])

        # Update booking
        booking.booking_status = BookingStatus.CONFIRMED
        booking.payment_status = PaymentStatus.SUCCESS
        booking.confirmed_at = timezone.now()
        booking.save(update_fields=["booking_status", "payment_status", "confirmed_at", "updated_at"])

        # Auditing
        BookingAudit.objects.create(
            booking=booking,
            action="payment_success",
            note=f"Payment of {payment.amount} {payment.currency} captured (Txn: {txn_id}).",
            metadata={"payment_id": str(payment.id), "transaction_id": txn_id},
            actor_id=payment.user_id,
        )
        BookingAudit.objects.create(
            booking=booking,
            action="booking_confirmed",
            note="Booking confirmed upon verified payment.",
            metadata={"order_id": order_id, "transaction_id": txn_id},
            actor_id=payment.user_id,
        )

        # Downstream post-payment tasks
        transaction.on_commit(
            lambda: send_booking_confirmed_email.delay(booking.id)
        )
        transaction.on_commit(
            lambda: generate_ticket_artifact.delay(booking.id)
        )
        transaction.on_commit(
            lambda: refresh_flight_cache.delay(booking.flight_id)
        )
        transaction.on_commit(
            lambda p=payment, b=booking: (
                RealtimeService.push_payment_event(p, "payment_success"),
                RealtimeService.push_booking_event(b, "booking_confirmed"),
            )
        )

        return payment

    @classmethod
    @transaction.atomic
    def record_payment_failure(
        cls,
        order_id: str,
        error_message: str = "Payment failed",
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Payment:
        """
        Records payment failure while keeping booking HELD until expires_at.
        """
        try:
            payment = Payment.objects.select_for_update().get(order_id=order_id)
        except Payment.DoesNotExist:
            raise ValidationError(f"Payment with order_id '{order_id}' does not exist.")

        payment.status = PaymentStatus.FAILED
        payment.error_message = error_message
        if metadata:
            payment.metadata.update(metadata)
        payment.save(update_fields=["status", "error_message", "metadata", "updated_at"])

        booking = Booking.objects.select_for_update().get(id=payment.booking_id)
        booking.payment_status = PaymentStatus.FAILED
        booking.save(update_fields=["payment_status", "updated_at"])

        BookingAudit.objects.create(
            booking=booking,
            action="payment_failed",
            note=f"Payment attempt failed: {error_message}",
            metadata={"payment_id": str(payment.id), "error": error_message},
            actor_id=payment.user_id,
        )
        transaction.on_commit(
            lambda p=payment, err=error_message: RealtimeService.push_payment_event(
                p, "payment_failed", extra={"error": err}
            )
        )

        return payment

    @classmethod
    @transaction.atomic
    def process_refund(
        cls,
        booking: Booking,
        reason: str = "Booking cancelled",
    ) -> Optional[Payment]:
        """
        Processes refund if booking was paid and fare rule allows refunds.
        """
        successful_payment = (
            Payment.objects.select_for_update()
            .filter(booking=booking, status=PaymentStatus.SUCCESS)
            .first()
        )
        if not successful_payment:
            return None

        fare_rule = booking.fare_rule
        # Check refundable policy
        if not fare_rule.refundable:
            BookingAudit.objects.create(
                booking=booking,
                action="refund_skipped",
                note="Non-refundable fare class; no refund dispatched.",
                metadata={"fare_rule_id": str(fare_rule.id)},
                actor_id=booking.user_id,
            )
            return successful_payment

        refund_amount = successful_payment.amount
        successful_payment.status = PaymentStatus.REFUNDED
        successful_payment.refunded_amount = refund_amount
        successful_payment.save(update_fields=["status", "refunded_amount", "updated_at"])

        booking.payment_status = PaymentStatus.REFUNDED
        booking.save(update_fields=["payment_status", "updated_at"])

        BookingAudit.objects.create(
            booking=booking,
            action="payment_refunded",
            note=f"Refund of {refund_amount} {booking.currency} processed: {reason}",
            metadata={"payment_id": str(successful_payment.id), "refund_amount": str(refund_amount)},
            actor_id=booking.user_id,
        )
        transaction.on_commit(
            lambda p=successful_payment, amt=str(refund_amount): RealtimeService.push_payment_event(
                p, "payment_refunded", extra={"refund_amount": amt}
            )
        )

        return successful_payment
