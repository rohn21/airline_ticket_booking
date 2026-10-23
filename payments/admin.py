from django.contrib import admin
from .models import Payment


@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ("id", "booking", "user", "provider", "amount", "currency", "status", "order_id", "transaction_id", "created_at")
    list_filter = ("status", "provider", "currency", "created_at")
    search_fields = ("booking__pnr", "order_id", "transaction_id", "user__email")
    readonly_fields = ("created_at", "updated_at")
