from decimal import Decimal
from django.db import models
from django.conf import settings
from core.models import BaseModel
from bookings.models import Booking


class PaymentProvider(models.TextChoices):
    STRIPE = "stripe", "Stripe"
    RAZORPAY = "razorpay", "Razorpay"
    MOCK = "mock", "Mock Gateway"


class PaymentStatus(models.TextChoices):
    PENDING = "pending", "Pending"
    SUCCESS = "success", "Success"
    FAILED = "failed", "Failed"
    REFUNDED = "refunded", "Refunded"


class Payment(BaseModel):
    """
    Financial payment record tracking transactions, gateway orders, and refunds.
    """
    booking = models.ForeignKey(
        Booking,
        on_delete=models.PROTECT,
        related_name="payments",
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="payments",
    )
    provider = models.CharField(
        max_length=20,
        choices=PaymentProvider.choices,
        default=PaymentProvider.MOCK,
    )
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    currency = models.CharField(max_length=10, default="INR")
    status = models.CharField(
        max_length=20,
        choices=PaymentStatus.choices,
        default=PaymentStatus.PENDING,
    )
    order_id = models.CharField(max_length=255, blank=True, null=True, db_index=True)
    transaction_id = models.CharField(max_length=255, blank=True, null=True, db_index=True)
    payment_method = models.CharField(max_length=50, blank=True, null=True)
    error_message = models.TextField(blank=True, null=True)
    refunded_amount = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    metadata = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["status"]),
            models.Index(fields=["provider"]),
            models.Index(fields=["order_id"]),
            models.Index(fields=["transaction_id"]),
            models.Index(fields=["booking", "status"]),
        ]

    def __str__(self):
        return f"Payment {self.id} - {self.booking.pnr} ({self.status}) [{self.amount} {self.currency}]"
